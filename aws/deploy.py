"""Deploy the S3 ingest path: bucket, token parameter, IAM role, log group, Lambda, trigger.

    python aws/deploy.py            prints what it would create or change, and touches nothing
    python aws/deploy.py --apply    creates or updates each piece (safe to run again)

Uses the AWS CLI's configured credentials and region (us-east-1). The bucket name carries
the account ID, read at run time, so it is not written in the repo. The token is read from
<FTA_TOOLS_DIR>/.flagship_bucket_token, outside the repo, and only ever sent to SSM.

Every piece is least privilege: the Lambda's role may read objects under exports/ in this
one bucket, read this one parameter, and write to its own log group. Nothing else.
"""
import io
import json
import os
import sys
import time
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

HERE = Path(__file__).resolve().parent
TOOLS_DIR = Path(os.environ.get("FTA_TOOLS_DIR", HERE.parent.parent / "tools"))
TOKEN_FILE = TOOLS_DIR / ".flagship_bucket_token"

FUNCTION = "fta-ingest"
ROLE = "fta-ingest-lambda"
PARAMETER = "/fta/bucket-intake-token"
LOG_GROUP = f"/aws/lambda/{FUNCTION}"
LOG_DAYS = 14
PREFIX = "exports/"
EXPIRE_DAYS = 30          # an export is only needed until it has landed in the tracker
INTAKE_URL = "https://n8n.mariomoreno.dev/webhook/fta-bucket-intake"
RUNTIME = "python3.13"


def policy(account, region, bucket):
    return {"Version": "2012-10-17", "Statement": [
        {"Sid": "ReadExports", "Effect": "Allow", "Action": "s3:GetObject",
         "Resource": f"arn:aws:s3:::{bucket}/{PREFIX}*"},
        {"Sid": "ReadToken", "Effect": "Allow", "Action": "ssm:GetParameter",
         "Resource": f"arn:aws:ssm:{region}:{account}:parameter{PARAMETER}"},
        {"Sid": "WriteOwnLogs", "Effect": "Allow", "Action": ["logs:CreateLogStream", "logs:PutLogEvents"],
         "Resource": f"arn:aws:logs:{region}:{account}:log-group:{LOG_GROUP}:*"},
    ]}


TRUST = {"Version": "2012-10-17", "Statement": [
    {"Effect": "Allow", "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}]}


def zipped_handler():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(HERE / "ingest_lambda" / "handler.py", "handler.py")
    return buf.getvalue()


def exists(call):
    try:
        call()
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] in ("404", "NoSuchBucket", "NoSuchEntity", "ParameterNotFound",
                                           "ResourceNotFoundException"):
            return False
        raise


def main():
    apply = "--apply" in sys.argv
    session = boto3.session.Session()
    region = session.region_name
    account = session.client("sts").get_caller_identity()["Account"]
    bucket = f"fta-exports-{account}"
    s3, ssm, iam = session.client("s3"), session.client("ssm"), session.client("iam")
    logs, lam = session.client("logs"), session.client("lambda")

    if not TOKEN_FILE.exists():
        sys.exit(f"no token at {TOKEN_FILE}")
    token = TOKEN_FILE.read_text(encoding="utf-8").strip()

    have = {
        "bucket": exists(lambda: s3.head_bucket(Bucket=bucket)),
        "parameter": exists(lambda: ssm.get_parameter(Name=PARAMETER)),
        "role": exists(lambda: iam.get_role(RoleName=ROLE)),
        "log group": bool(logs.describe_log_groups(logGroupNamePrefix=LOG_GROUP)["logGroups"]),
        "function": exists(lambda: lam.get_function(FunctionName=FUNCTION)),
    }
    print(f"Account {account}, region {region}")
    for piece, name in [("bucket", bucket), ("parameter", PARAMETER), ("role", ROLE),
                        ("log group", LOG_GROUP), ("function", FUNCTION)]:
        print(f"  {piece:10} {name}: {'exists, will be brought in line' if have[piece] else 'will be created'}")
    print(f"  trigger    s3:ObjectCreated under {PREFIX}*.csv -> {FUNCTION}; posts to {INTAKE_URL}")
    if not apply:
        print("Dry run: nothing changed. Run again with --apply to deploy.")
        return

    # 1. The bucket: private, encrypted, exports expire after EXPIRE_DAYS.
    if not have["bucket"]:
        s3.create_bucket(Bucket=bucket)  # us-east-1 takes no LocationConstraint
    s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
    s3.put_bucket_encryption(Bucket=bucket, ServerSideEncryptionConfiguration={
        "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]})
    s3.put_bucket_lifecycle_configuration(Bucket=bucket, LifecycleConfiguration={"Rules": [{
        "ID": "expire-exports", "Status": "Enabled", "Filter": {"Prefix": PREFIX},
        "Expiration": {"Days": EXPIRE_DAYS}}]})
    print("  bucket ready")

    # 2. The token, as a SecureString (standard tier, free). Never printed.
    ssm.put_parameter(Name=PARAMETER, Value=token, Type="SecureString", Overwrite=True,
                      Description="FTA Bucket Intake X-Bucket-Token; read by the fta-ingest Lambda")
    print("  parameter written")

    # 3. The role and its one inline policy.
    if not have["role"]:
        iam.create_role(RoleName=ROLE, AssumeRolePolicyDocument=json.dumps(TRUST),
                        Description="fta-ingest Lambda: read exports/, read its token, write its logs")
    role_arn = iam.get_role(RoleName=ROLE)["Role"]["Arn"]
    iam.put_role_policy(RoleName=ROLE, PolicyName="fta-ingest", PolicyDocument=json.dumps(policy(account, region, bucket)))
    print("  role ready")

    # 4. The log group, made here so it has a retention and the role needs no CreateLogGroup.
    if not have["log group"]:
        logs.create_log_group(logGroupName=LOG_GROUP)
    logs.put_retention_policy(logGroupName=LOG_GROUP, retentionInDays=LOG_DAYS)
    print("  log group ready")

    # 5. The function. A new role takes a few seconds to be usable by Lambda, so creation retries.
    env = {"Variables": {"INTAKE_URL": INTAKE_URL, "TOKEN_PARAMETER": PARAMETER}}
    if not have["function"]:
        for attempt in range(12):
            try:
                lam.create_function(FunctionName=FUNCTION, Runtime=RUNTIME, Role=role_arn,
                                    Handler="handler.handler", Code={"ZipFile": zipped_handler()},
                                    Timeout=30, MemorySize=128, Environment=env,
                                    Description="FTA: check a tracker export from S3, post good rows to Bucket Intake")
                break
            except ClientError as e:
                if "cannot be assumed" not in str(e) or attempt == 11:
                    raise
                time.sleep(5)
        lam.get_waiter("function_active_v2").wait(FunctionName=FUNCTION)
    else:
        lam.update_function_code(FunctionName=FUNCTION, ZipFile=zipped_handler())
        lam.get_waiter("function_updated_v2").wait(FunctionName=FUNCTION)
        lam.update_function_configuration(FunctionName=FUNCTION, Runtime=RUNTIME, Role=role_arn,
                                          Handler="handler.handler", Timeout=30, MemorySize=128, Environment=env)
        lam.get_waiter("function_updated_v2").wait(FunctionName=FUNCTION)
    function_arn = lam.get_function(FunctionName=FUNCTION)["Configuration"]["FunctionArn"]
    print("  function ready")

    # 6. Let this bucket, in this account, invoke the function; then point the bucket at it.
    try:
        lam.add_permission(FunctionName=FUNCTION, StatementId="s3-exports", Action="lambda:InvokeFunction",
                           Principal="s3.amazonaws.com", SourceArn=f"arn:aws:s3:::{bucket}", SourceAccount=account)
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceConflictException":
            raise
    s3.put_bucket_notification_configuration(Bucket=bucket, NotificationConfiguration={
        "LambdaFunctionConfigurations": [{
            "Id": "exports-to-fta-ingest", "LambdaFunctionArn": function_arn, "Events": ["s3:ObjectCreated:*"],
            "Filter": {"Key": {"FilterRules": [{"Name": "prefix", "Value": PREFIX},
                                               {"Name": "suffix", "Value": ".csv"}]}}}]})
    print(f"  trigger ready. Upload with: aws s3 cp data/s3_check.csv s3://{bucket}/{PREFIX}s3_check.csv")


if __name__ == "__main__":
    main()
