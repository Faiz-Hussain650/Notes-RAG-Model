# Deploying to AWS

```text
rag-app.<domain>   Cloudflare Pages (frontend)
rag-api.<domain>   Cloudflare -> load balancer -> ECS Fargate (ap-south-1)
                                                   |- express
                                                   |- worker
                                                   |- ai
                                                   `- redis
Outside AWS        Qdrant Cloud (vectors), Infisical (secrets)
```

**This costs money while it is up**, whether anyone uses it or not: about $0.28 an
hour ($6.60 a day, $200 a month) with one AI task and about $0.38 an hour with two.
Most of it is Fargate and the NAT gateway. Deploy it, record your demo, and run
`terraform destroy` (step 8).

Do steps 1 and 2 of the [README](README.md) first. They create the S3 buckets and
IAM roles that everything here depends on. `terraform output` in `infra/bootstrap`
shows their names again.

You also need a domain that is on your Cloudflare account. `example.com` stands for
it below.

## 1. Cloudflare

In the dashboard, open your domain:

- **SSL/TLS > Overview**: set the mode to Full (strict).
- **SSL/TLS > Origin Server**: turn on Authenticated Origin Pulls. The load balancer
  rejects everything that doesn't come through Cloudflare, so without this you get
  a 5xx error on every request. It applies to the whole domain.
- **Overview**: copy the Zone ID and the Account ID.
- **My Profile > API Tokens**: create a token with *Zone / DNS / Edit* and
  *Account / Cloudflare Pages / Edit*.

## 2. Qdrant Cloud

Create a free cluster on https://cloud.qdrant.io and an API key for it. Copy the
cluster URL and the key. Free clusters get suspended after a week without use.

## 3. Infisical

The containers read their settings from here when they start.

1. Create a project on https://app.infisical.com and copy its Project ID from the
   project settings.
2. Add these secrets to the **Production** environment, at the root path:

   | Secret | Value |
   | --- | --- |
   | `GROQ_API_KEY` | same as in `.env` |
   | `JINA_API_KEY` | same as in `.env` |
   | `QDRANT_URL` | `https://<your cluster>.cloud.qdrant.io:6333` |
   | `QDRANT_API_KEY` | from step 2 |
   | `QDRANT_COLLECTION` | `notes` |
   | `S3_REGION` | `ap-south-1` |
   | `S3_BUCKET_NAME` | the `uploads_bucket` output |
   | `REDIS_URL` | `redis://redis:6379` |
   | `AI_SERVICE_URL` | `http://ai:8000` |
   | `CORS_ORIGINS` | `https://rag-app.example.com` |

   Leave the S3 keys out, the containers use their IAM role.
3. Go to **Access Control > Machine Identities** and create an identity. Replace its
   Universal Auth with **AWS Auth**, and put the `task_role_arn` output into
   *Allowed Principal ARNs*. Give it the Viewer role on the project and copy the
   Identity ID.

## 4. Create the image registry

```bash
cd infra
cp terraform.tfvars.example terraform.tfvars   # and fill it in
terraform init
terraform apply -target=aws_ecr_repository.rag_registry
cd ..
```

The registry comes first because ECS can't start containers from images that
don't exist yet.

## 5. Build the images

GitHub Actions builds them. Fargate needs x86 images, and an Apple Silicon Mac
would have to emulate that.

```bash
gh variable set AWS_ROLE_ARN --body "$(terraform -chdir=infra/bootstrap output -raw github_role_arn)"
gh variable set API_URL --body "https://rag-api.example.com"
gh secret set CLOUDFLARE_PAGES_PROJECT --body "rag-app"
gh secret set CLOUDFLARE_ACC_ID     # asks for the value
gh secret set CLOUDFLARE_API        # asks for the value

gh workflow run ai_service-ecr.yml
gh workflow run backend-ecr.yml
gh run watch
```

The workflows build what is on `main`, so push your changes first. Pushing already
starts them. The frontend one fails until step 6 has created the Pages project,
that is expected.

Wait until both show up:

```bash
aws ecr list-images --repository-name rag_codebase --query 'imageIds[].imageTag'
# needs ai-latest and backend-latest
```

## 6. Create everything else

```bash
terraform -chdir=infra apply
gh workflow run frontend-cloudflare.yml
```

## 7. Check it

```bash
aws ecs describe-services --cluster rag_project \
  --services rag_express_service rag_worker_service rag_ai_service rag_redis_service \
  --query 'services[].[serviceName,runningCount,desiredCount]' --output table

aws logs tail /ecs/notes-rag-logs --follow

curl https://rag-api.example.com/health
```

Once the counts match and the curl says `healthy`, open https://rag-app.example.com.

After changing the code, let GitHub build the image and then restart the service:

```bash
aws ecs update-service --cluster rag_project --service rag_ai_service --force-new-deployment
```

## 8. Take it down

```bash
terraform -chdir=infra destroy
```

`infra/bootstrap` can stay, it costs next to nothing and the local setup uses its
bucket. To remove that too, run `terraform -chdir=infra/bootstrap destroy`.

## Common problems

| What you see | Why |
| --- | --- |
| GitHub: `Not authorized to perform sts:AssumeRoleWithWebIdentity` | `github_sub_prefix` is wrong. Repos made after 15 July 2026 have numeric ids in it, see step 2 of the README |
| Bootstrap: the OIDC provider already exists | Your account has it from another project. Run `terraform import aws_iam_openid_connect_provider.github arn:aws:iam::<account id>:oidc-provider/token.actions.githubusercontent.com`. A later destroy would then delete it for that project too |
| Tasks stop with `CannotPullContainerError` | The images from step 5 are missing. Build them, then force a new deployment |
| Tasks stop right after starting | Usually Infisical: wrong identity or project id, or a missing secret. The log says which |
| Cloudflare error 520 to 526 | Authenticated Origin Pulls or Full (strict) is off |
| CORS error in the browser | `CORS_ORIGINS` has to match the frontend URL exactly, without a slash at the end |
| The AI task dies on "Advance text detection" | OCR needs a lot of memory. Raise `memory` of `ai_task` in `infra/backend/task_def.tf` |

Redis has no persistent storage here. If its task restarts, chat history and
uploads that are still being processed are lost.
