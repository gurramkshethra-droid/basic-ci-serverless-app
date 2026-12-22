# Basic CI Serverless App

A hands-on serverless task-management project demonstrating continuous integration with GitHub Actions and deployment to AWS using AWS SAM.

## Architecture

![AWS Serverless CI Architecture](architecture.png)

## AWS Services

- **AWS Lambda** — runs the task-management handler.
- **Amazon DynamoDB** — stores task records in the `TasksTable` table.
- **Amazon S3** — stores task attachments in the project bucket.
- **Amazon CloudWatch** — stores Lambda execution logs.
- **AWS IAM** — provides permissions for Lambda to access the required AWS services.
- **AWS SAM / CloudFormation** — builds and deploys the serverless infrastructure.

## CI Pipeline

The GitHub Actions workflow runs:

1. Flake8 — Python linting.
2. Pytest — automated tests.
3. cfn-lint — CloudFormation/SAM template validation.

## Project Structure

```text
basic-ci-serverless-app/
├── src/
│   └── handler.py
├── tests/
├── dashboard/
├── .github/
│   └── workflows/
│       └── ci.yml
├── template.yaml
├── samconfig.toml
└── README.md
```

## Deployment

The application was built and deployed using AWS SAM.

```powershell
sam validate --lint
sam build
sam deploy
```

## Verification

The deployed AWS resources were checked in the AWS Management Console:

- Lambda function: `BasicTaskFunction`
- DynamoDB table: `TasksTable`
- S3 project bucket: `basic-ci-serverless-app-taskbucket-funbcyyycbbm`
- CloudWatch log group: `/aws/lambda/BasicTaskFunction`

The GitHub Actions workflow was also checked in the repository's **Actions** tab.

> Add your own genuine AWS Console and GitHub Actions screenshots below before publishing this README.

## Screenshots

Create a `screenshots/` folder and add:

- `lambda.png`
- `dynamodb.png`
- `s3.png`
- `cloudwatch.png`
- `github-actions.png`

Then insert them here:

### Lambda
![Lambda](screenshots/lambda.png)

### DynamoDB
![DynamoDB](screenshots/dynamodb.png)

### S3
![S3](screenshots/s3.png)

### CloudWatch
![CloudWatch](screenshots/cloudwatch.png)

### GitHub Actions
![GitHub Actions](screenshots/github-actions.png)
