# Shelly weather plug

An AWS Lambda function that turns a Shelly smart plug **on** when it's at least
60°F and dry outside, and **off** otherwise. It checks every 10 minutes.

```
EventBridge Scheduler ──► Lambda ──► Open-Meteo    current weather at your coordinates
  every 10 minutes          │
                            ├──────► SSM           encrypted Shelly auth key
                            └──────► Shelly Cloud  plug on or off
```

It was written for a Gen4 plug and uses version 2 of the
[Shelly Cloud Control API](https://shelly-api-docs.shelly.cloud/cloud-control-api/communication-v2),
which Shelly labels as beta. The Lambda is plain Python with no packages to install.

## How it behaves

- **Weather is model data**, not a rain gauge, so a very local shower can be missed.
  Precipitation covers the previous 15 minutes.
- **If the weather can't be fetched** after retries, the plug is turned off and the
  run is marked as failed.
- **Manual changes don't last.** The state is sent on every run, so switching the
  plug by hand holds for at most 10 minutes.
- **If Shelly can't be reached** or the plug is offline, the plug stays as it was.
  The failure shows only in the Lambda's logs and metrics.

Don't rely on this for anything where the plug being in the wrong state would be dangerous.

## What you need

- A Shelly plug connected to Shelly Cloud
- An AWS account that you sign in to through IAM Identity Center
- [OpenTofu](https://opentofu.org/) (version in `.opentofu-version`), the AWS CLI and Python 3

## Set up AWS access

`infra/claude-deploy-role.cfn.yaml` creates an S3 bucket for OpenTofu state and a
deploy role that can only touch this project's resources. That makes the role safe
to hand to a coding agent, which is where its name comes from. Any role it creates
is held to a permissions boundary.

Create the stack once with an administrator profile, here called `my-admin`:

```sh
aws cloudformation deploy --profile my-admin --region us-east-2 \
  --stack-name shelly-weather-plug-deploy-access \
  --template-file infra/claude-deploy-role.cfn.yaml \
  --capabilities CAPABILITY_NAMED_IAM
```

If your permission set isn't called `AdministratorAccess`, add
`--parameter-overrides SsoPermissionSetName=YourPermissionSet`.

Then add a profile for the deploy role to `~/.aws/config`:

```ini
[profile shelly-deploy]
source_profile = my-admin
role_arn = arn:aws:iam::123456789012:role/claude-shelly-weather-plug-deploy
region = us-east-2
```

## Deploy

1. Copy `infra/terraform.tfvars.example` to `infra/terraform.tfvars` and fill it in.
   It's gitignored, because it holds your location and device ID.
2. Store your Shelly auth key. The script prompts for it and saves it encrypted in
   SSM Parameter Store, so it never enters the code or the OpenTofu state:

   ```sh
   scripts/set-auth-key.sh my-admin us-east-2
   ```

3. Deploy. The Lambda starts controlling the plug right away.

   ```sh
   export AWS_PROFILE=shelly-deploy
   cd infra
   tofu init
   tofu plan -out=deploy.tfplan
   tofu apply deploy.tfplan
   ```

To change the temperature, set `min_temp_f` in `terraform.tfvars` and deploy again.

Changing your Shelly password changes the auth key. Run step 2 again if you do;
the next run picks it up.

## Check and operate

```sh
# Run it now
aws lambda invoke --function-name shelly-weather-plug --profile shelly-deploy /dev/stdout

# Watch the logs
aws logs tail /aws/lambda/shelly-weather-plug --follow --profile shelly-deploy

# Run the tests, from the project root
python3 -m unittest discover -s tests
```

To pause it, add `state = "DISABLED"` to the schedule in `infra/main.tf` and deploy.

To remove it, run `tofu destroy` in `infra`, then delete the
`/shelly-weather-plug/auth-key` SSM parameter and the CloudFormation stack. The
stack leaves its state bucket behind; delete that by hand.

## License

Copyright 2026 Nicole Roy. Licensed under the [Apache License 2.0](LICENSE).

Weather data by [Open-Meteo.com](https://open-meteo.com/), under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its free API is for
non-commercial use.

This project isn't affiliated with Shelly.
