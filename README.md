# Notes RAG Model

Ask questions about your own study material and get answers that come only from it.

Upload your lecture notes and your course syllabus as PDFs, then ask questions in a
chat. The app finds the relevant parts of your documents and uses them to write a
clear, exam-ready answer. If the answer is not in your documents, it says so
instead of guessing.

<div align="center">
  <img width="1600" height="1161" alt="NotesAssist chat screen" src="https://github.com/user-attachments/assets/4cc04077-c2b2-4f32-8312-ff3d562f80c0" />
</div>

---

## Contents

1. [Features](#features)
2. [How it works](#how-it-works)
3. [Tech stack](#tech-stack)
4. [Project structure](#project-structure)
5. [Run it on your computer](#run-it-on-your-computer)
6. [Run it without Docker (for development)](#run-it-without-docker-for-development)
7. [Deploy to AWS](#deploy-to-aws)
8. [Measuring quality](#measuring-quality)
9. [Troubleshooting](#troubleshooting)
10. [License](#license)

---

## Features

- **Grounded answers.** Every answer is built from your own documents, not from
  the model's general knowledge.
- **Notes and syllabus together.** Upload 1 to 3 notes PDFs and 1 syllabus PDF per
  session.
- **Follow-up questions.** The chat remembers the conversation, so you can ask
  "explain that in more detail".
- **Answers shaped to the question.** Definitions are short, comparisons come as
  tables, and "explain" questions get step-by-step answers.
- **Background processing.** Large PDFs are processed in the background, so the
  page never freezes.
- **Private sessions.** Each session only sees its own documents, and the data is
  deleted automatically after 24 hours.
- **Measured quality.** A benchmark with 45 test questions scores both the search
  and the answers.

---

## How it works

```text
             Browser (React)
               |         |
   1. Upload PDFs        4. Ask a question
               |         |
               v         v
         Express API ------------------> AI service (FastAPI)
               |                           |  a. find matching chunks in Qdrant
      saves PDFs to S3                     |  b. rerank them with Jina
      puts a job in the queue              |  c. write the answer with Groq
               |                           |
               v                           |
        Redis queue (BullMQ)               |
               |                           |
               v                           |
            Worker -- 2. process PDF ----> AI service
                                           |  read PDF with Docling
                                           |  split into chunks
                                           |  3. store the chunks in Qdrant
```

1. **Upload.** The browser sends the PDFs to the Express API, which saves them in
   Amazon S3 and adds one job per PDF to a queue.
2. **Process.** A worker picks up each job and asks the AI service to process the
   PDF. The browser checks every two seconds until all PDFs are done.
3. **Index.** The AI service turns the PDF into text, splits it into small chunks,
   converts each chunk into a vector and stores it in Qdrant, tagged with your
   session.
4. **Answer.** For each question, the AI service finds the most similar chunks,
   reorders them by relevance and sends the best ones to the language model,
   together with the earlier conversation.

---

## Tech stack

| Part | Technology |
| --- | --- |
| Frontend | React, TypeScript, Vite |
| API and worker | Node.js, Express, BullMQ |
| AI service | Python, FastAPI, LangChain |
| PDF reading | Docling |
| Embeddings | `BAAI/bge-small-en-v1.5` (Hugging Face) |
| Vector database | Qdrant |
| Reranking | Jina Reranker |
| Language model | `openai/gpt-oss-120b` on Groq |
| Queue and chat history | Redis |
| File storage | Amazon S3 |
| Infrastructure | Docker, Terraform, AWS ECS Fargate, Cloudflare |
| CI/CD | GitHub Actions, Jenkins |
| Secrets in production | Infisical |

---

## Project structure

```text
Notes-RAG-Model/
├── frontend/              React app (chat screen and file upload)
├── backend/               Express API and the background worker
│   ├── index.js           API routes: upload, status, chat
│   └── worker.js          Processes the queued PDFs
├── app/                   AI service code
│   ├── core/              Settings, prompts and Redis connection
│   ├── rag/               Chunking, embeddings, search and reranking
│   └── utils/             PDF to text conversion
├── main.py                AI service API routes
├── server.py              Starts the AI service
├── evals/                 Quality benchmark
├── infra/                 Terraform for AWS and Cloudflare
│   └── bootstrap/         S3 buckets and IAM roles (created first)
├── docker-compose.yml     Runs the whole app on your computer
├── .env.example           Template for your settings
├── README.md              This file
└── DEPLOY.md              Step-by-step AWS deployment guide
```

---

## Run it on your computer

This takes about 30 minutes the first time. Everything runs in Docker except file
storage, which uses an S3 bucket in your own AWS account.

Run all commands in the **Terminal** app.

### Step 1. Install the tools

1. Install **Docker Desktop** from [docker.com](https://www.docker.com/products/docker-desktop/)
   and open it. On a Mac with an M-series chip, choose the Apple Silicon version.
2. In Docker Desktop, open **Settings > Resources**, set **Memory** to at least
   **8 GB**, and click **Apply & Restart**.
3. Install [Homebrew](https://brew.sh) if you don't have it, then run:

   ```bash
   brew tap hashicorp/tap
   brew install hashicorp/tap/terraform awscli gh
   ```

**Check:** each of these commands prints a version number.

```bash
docker --version
terraform -version
aws --version
gh --version
```

### Step 2. Get your API keys

| Service | What it is for | Where to get it |
| --- | --- | --- |
| Groq | Writes the answers (required) | [console.groq.com/keys](https://console.groq.com/keys) |
| Jina | Improves the search results (optional) | [jina.ai/reranker](https://jina.ai/reranker) |

Both have a free tier. Keep the keys somewhere safe, you need them in step 6.

### Step 3. Connect your computer to AWS

1. Sign in to the [AWS Console](https://console.aws.amazon.com) and open **IAM**.
2. Go to **Users > Create user** and name it `terraform-admin`.
3. Choose **Attach policies directly**, select **AdministratorAccess**, and create
   the user.
4. Open the user, go to **Security credentials > Create access key**, and choose
   **Command Line Interface (CLI)**.
5. Copy the **Access key** and the **Secret access key**. AWS shows the secret only
   once.
6. Run:

   ```bash
   aws configure
   ```

   | Question | Answer |
   | --- | --- |
   | AWS Access Key ID | your access key |
   | AWS Secret Access Key | your secret access key |
   | Default region name | `ap-south-1` |
   | Default output format | `json` |

**Check:** the first command shows your account number, the second shows `ap-south-1`.

```bash
aws sts get-caller-identity
aws configure get region
```

> **Note:** IAM pages in the console show the region as **Global**. That is
> normal, because IAM is not tied to a region. When you open S3, ECS or CloudWatch,
> switch the region at the top right to **Asia Pacific (Mumbai)** to see your
> resources.

### Step 4. Connect your computer to GitHub

```bash
gh auth login
```

Choose **GitHub.com**, then **HTTPS**, then **Yes**, then **Login with a web browser**,
and follow the instructions.

### Step 5. Create the S3 bucket and AWS roles

This creates the bucket where uploaded PDFs are stored, plus the roles used later
by the AWS deployment. All of it is free or close to free.

```bash
cd ~/Desktop/Notes-Model-RAG/infra/bootstrap

curl -fo cloudflare-ca.pem https://developers.cloudflare.com/ssl/static/authenticated_origin_pull_ca.pem

echo "github_sub_prefix = \"$(gh api repos/Faiz-Hussain650/Notes-RAG-Model/actions/oidc/customization/sub --jq .sub_claim_prefix)\"" > terraform.tfvars

cat terraform.tfvars
```

The last command should show a line like
`github_sub_prefix = "repo:Faiz-Hussain650@123/Notes-RAG-Model@456"`.
If the quotes are empty, repeat step 4.

Now create the resources. Type `yes` when Terraform asks.

```bash
terraform init
terraform apply
```

At the end Terraform prints four values. Copy **`uploads_bucket`**. You can show
them again at any time with `terraform output`.

Finally, create the access key that the app itself uses for S3:

```bash
aws iam create-access-key --user-name notes-rag-local
```

Copy **`AccessKeyId`** and **`SecretAccessKey`**. The secret is shown only once.

### Step 6. Add your settings

```bash
cd ~/Desktop/Notes-Model-RAG
cp .env.example .env
open -e .env
```

Fill in these values and save the file. Leave the other lines as they are.

| Setting | Value |
| --- | --- |
| `GROQ_API_KEY` | your Groq key |
| `JINA_API_KEY` | your Jina key, or leave empty |
| `S3_BUCKET_NAME` | the `uploads_bucket` value from step 5 |
| `S3_ACCESS_KEY` | the `AccessKeyId` from step 5 |
| `S3_SECRET_ACCESS_KEY` | the `SecretAccessKey` from step 5 |

> **Important:** use the `notes-rag-local` key here, not your administrator key.
> The `.env` file is ignored by Git, so your keys are never uploaded to GitHub.

### Step 7. Start the app

```bash
docker compose up --build
```

The first start takes 10 to 20 minutes, because Docker downloads PyTorch and the
AI models. Later starts take less than a minute.

The app is ready when you see this line in the logs:

```text
Worker waiting for jobs
```

Keep this Terminal window open while you use the app.

### Step 8. Use the app

1. Open **[http://localhost](http://localhost)** in your browser.
2. Add **1 to 3 notes PDFs** and **exactly 1 syllabus PDF**.
   - Each file must be smaller than 10 MB.
   - Use PDFs with selectable text. Scanned pages are not supported locally.
3. Type your question and click **Generate Answer**.
4. Ask follow-up questions in the chat box at the bottom.

The first PDF you ever upload takes longer, because the PDF reader downloads its
model at that point.

| Address | What it is |
| --- | --- |
| [http://localhost](http://localhost) | The app |
| [http://localhost:8000/docs](http://localhost:8000/docs) | AI service API documentation |
| [http://localhost:6333/dashboard](http://localhost:6333/dashboard) | Qdrant dashboard, shows the stored chunks |

### Step 9. Stop the app

Press `Ctrl + C` in the Terminal window, then run:

```bash
docker compose down
```

Next time, start it again with `docker compose up`. To also delete the stored
documents and downloaded models, run `docker compose down -v`.

---

## Run it without Docker (for development)

Use this when you are changing the code and want faster restarts. Redis and Qdrant
still run in Docker. Each block below runs in its own Terminal window.

```bash
# Window 1: Redis and Qdrant
docker compose up redis qdrant
```

```bash
# Window 2: AI service (Python 3.11)
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python server.py
```

```bash
# Window 3: Express API
cd backend
cp .env.example .env      # fill in the S3 values
npm install
npm run express
```

```bash
# Window 4: worker
cd backend
npm run worker
```

```bash
# Window 5: frontend, opens on http://localhost:5173
cd frontend
cp .env.example .env
npm install
npm run dev
```

---

## Deploy to AWS

The app can run on AWS so anyone can use it from a public web address.

| Part | Where it runs |
| --- | --- |
| Frontend | Cloudflare Pages |
| Express API, worker, AI service, Redis | AWS ECS Fargate in Mumbai (`ap-south-1`) |
| Uploaded PDFs | Amazon S3 |
| Vectors | Qdrant Cloud |
| Secrets | Infisical |

> **Cost warning:** the AWS deployment costs about **$0.28 per hour** (around
> $200 per month) for as long as it is running, even when nobody uses it. Deploy it
> when you need it and delete it afterwards with `terraform destroy`.

You need your own domain on Cloudflare. Finish [Run it on your computer](#run-it-on-your-computer)
first, then follow the full guide in **[DEPLOY.md](DEPLOY.md)**.

---

## Measuring quality

The `evals/` folder contains a benchmark of 45 questions. Each question lists the
chunks that should be found and the expected answer.

**Search quality:** hit rate, recall, precision, MRR, MAP and nDCG.
**Answer quality:** relevancy, correctness and hallucination, scored by an LLM judge.

To run it:

1. Put the source PDFs in `evals/pdfs/`. They are not included in the repository.
2. Start the app (the AI service must run on port 8000).
3. Run:

   ```bash
   pip install -r evals/requirements.txt
   python -m evals.embeddings_to_qdrant
   python -m evals.RAG_benchmarking_pipeline
   ```

---

## Troubleshooting

To see what went wrong, open a second Terminal window in the project folder and run:

```bash
docker compose logs aiservice --tail 50
docker compose logs worker --tail 50
docker compose logs backend --tail 50
```

| Problem | Solution |
| --- | --- |
| `Missing environment variables: ...` | A value in `.env` is empty. Fill it in and restart. |
| `AiService is unhealthy` | The AI service is still downloading models or has crashed. Check its logs. |
| `port 80 is already allocated` | Another program uses port 80. In `docker-compose.yml`, change `"80:80"` to `"8080:80"` and open http://localhost:8080. |
| `No text found in the PDF. Is it a scan?` | The PDF has no selectable text. Use a different PDF. |
| `Access Denied` from S3 | Check `S3_BUCKET_NAME` and both S3 keys in `.env`. |
| "I couldn't find sufficient information..." | No part of your documents matched the question closely enough. Ask more specifically. |
| `429` or `rate limit` from Groq | The free tier allows a limited number of requests per minute. Wait a minute and try again. |
| Docker is very slow or crashes | Give Docker more memory in **Settings > Resources**. |

---

## License

Released under the MIT License.
