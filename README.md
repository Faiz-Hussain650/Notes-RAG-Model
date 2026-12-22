# Notes RAG Model

Upload your lecture notes and a syllabus as PDFs, then ask questions about them.
The answers only use what is in your documents.

<div align="center">
  <img width="1600" height="1161" alt="NotesAssist chat" src="https://github.com/user-attachments/assets/4cc04077-c2b2-4f32-8312-ff3d562f80c0" />
</div>

## How it works

```text
Browser (React)
   |
   |  1. upload PDFs                          4. ask a question
   v                                                |
Express ----> S3                                    v
   |                                     FastAPI AI service
   v                                        |- search Qdrant (this session only)
Redis queue (BullMQ)                        |- rerank with Jina
   |                                        `- answer with Groq (gpt-oss-120b)
   v
Worker --2. process this PDF--> FastAPI AI service
                                   `- 3. Docling -> chunks -> embeddings -> Qdrant
```

Parsing a PDF is slow, so the upload returns right away and the browser polls
until the worker is done. Chunks belong to a session and expire after a day.

| Folder | What's in it |
| --- | --- |
| `frontend/` | React + Vite app |
| `backend/` | Express API and the BullMQ worker |
| `main.py`, `app/` | FastAPI service: parsing, search, answers |
| `evals/` | Benchmark for retrieval and answer quality |
| `infra/` | Terraform for AWS and Cloudflare, see [DEPLOY.md](DEPLOY.md) |

## Run it on your laptop

Everything runs in Docker except S3, which is a real bucket in your AWS account.

### 1. Install the tools

Docker Desktop (give it at least 8 GB of memory under Settings > Resources), and then:

```bash
brew tap hashicorp/tap
brew install hashicorp/tap/terraform awscli gh
```

### 2. Create the S3 bucket and the AWS roles

You need an AWS user that can create buckets and IAM roles.

```bash
aws configure        # region: ap-south-1
gh auth login

cd infra/bootstrap
curl -fo cloudflare-ca.pem https://developers.cloudflare.com/ssl/static/authenticated_origin_pull_ca.pem
echo "github_sub_prefix = \"$(gh api repos/Faiz-Hussain650/Notes-RAG-Model/actions/oidc/customization/sub --jq .sub_claim_prefix)\"" > terraform.tfvars
cat terraform.tfvars   # should look like repo:Faiz-Hussain650@123/Notes-RAG-Model@456

terraform init
terraform apply
aws iam create-access-key --user-name notes-rag-local
cd ../..
```

Keep the `uploads_bucket` output and the access key, the next step needs them. The
roles and the certificate are only used by the AWS deployment, but they are free.

### 3. Fill in .env

```bash
cp .env.example .env
```

| Variable | Where to get it |
| --- | --- |
| `GROQ_API_KEY` | https://console.groq.com/keys |
| `JINA_API_KEY` | https://jina.ai/reranker (optional) |
| `S3_BUCKET_NAME` | the `uploads_bucket` output from step 2 |
| `S3_ACCESS_KEY`, `S3_SECRET_ACCESS_KEY` | the access key from step 2 |

### 4. Start it

```bash
docker compose up --build
```

The first start is slow because it installs PyTorch and downloads the embedding
model. Wait for `Worker waiting for jobs` in the logs, then open http://localhost.

Upload one to three notes PDFs **and** one syllabus PDF (both are required), type a
question and press Generate Answer. The very first PDF takes longer, Docling
downloads its layout model for it.

```bash
docker compose down      # stop
docker compose down -v   # stop and delete the stored vectors and models
```

### When something goes wrong

| What you see | Why |
| --- | --- |
| `Missing environment variables: ...` | Something in `.env` is still empty |
| `dependency failed to start: ... AiService is unhealthy` | The AI service crashed or is still downloading. Check `docker compose logs aiservice` |
| Port 80 is already allocated | Change `"80:80"` to `"8080:80"` in `docker-compose.yml` |
| `No text found in the PDF. Is it a scan?` | OCR is off locally, use a PDF with selectable text |
| "Couldn't find sufficient information" for everything | No chunk scored above `MIN_SCORE` in `app/rag/vectorstore.py`. Ask something more specific |
| `429` from Groq | The free tier has a limit per minute, wait a bit |

## Working on the code

Run only Redis and Qdrant in Docker, and the rest directly:

```bash
docker compose up redis qdrant

# AI service
python3.11 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python server.py

# Express, then the worker in another terminal
cd backend
cp .env.example .env   # fill in the S3 values
npm install
npm run express
npm run worker

# frontend, on http://localhost:5173
cd frontend
cp .env.example .env
npm install
npm run dev
```

## Benchmark

`evals/questions_with_chunks_and_relevance.json` has 45 questions with the chunks
that should be found for each one. The PDFs they come from are not in the repo, put
them in `evals/pdfs/` first. The AI service has to be running.

```bash
pip install -r evals/requirements.txt
python -m evals.embeddings_to_qdrant
python -m evals.RAG_benchmarking_pipeline
```

It reports hit rate, recall, precision, MRR, MAP and nDCG for the search, and answer
relevancy, correctness and hallucination for the answers.

## License

MIT
