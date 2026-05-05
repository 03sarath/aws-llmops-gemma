# Gemma Chat — Complete Setup Guide

## How It Works

```
Your Local Machine
  1. Download gemma.gguf
  2. docker build  ← model baked inside
  3. docker push   → Docker Hub

Every deployment after that (fully automated):
  GitHub push
      ↓
  CodePipeline
      ↓
  CodeBuild → SSH into EC2 → docker pull → docker run
      ↓
  Manual Approval
      ↓
  Same on Prod EC2
```

You never touch EC2 manually after initial setup.

---

## Project Structure

```
gemma-final/
├── api/
│   ├── server.py
│   └── requirements.txt
├── ui/
│   └── index.html
├── model/
│   └── gemma.gguf        ← put your model here before building (gitignored)
├── Dockerfile
├── buildspec.yml
├── .gitignore
└── README.md
```

---

## Step 1 — Download Model & Build Docker Image

### 1.1 Download Gemma GGUF model

```bash
# Create model folder
mkdir -p model

# Download Gemma 2B Q4 quantized (~1.5 GB)
curl -L -o model/gemma.gguf \
  https://huggingface.co/bartowski/gemma-2-2b-it-GGUF/resolve/main/gemma-2-2b-it-Q4_K_M.gguf
```

### 1.2 Build Docker image (model baked inside)

```bash
docker build -t yourname/gemma-app:latest .
```

> Image will be ~2.5 GB (model + Python + dependencies). This is normal.

### 1.3 Push to Docker Hub

```bash
docker login
docker push yourname/gemma-app:latest
```

> Every time you update code or model — rebuild and push. Pipeline does the rest.

---

## Step 2 — Create EC2 Instances (Dev + Prod)

Repeat for both dev and prod.

### 2.1 Launch EC2

1. Go to **EC2 → Launch Instance**
2. Settings:
   - Name: `gemma-dev` / `gemma-prod`
   - AMI: **Ubuntu Server 22.04 LTS**
   - Instance type: `t3.medium` (dev) / `t3.large` (prod)
   - Key pair: Create new → name `gemma-key` → **Download .pem and save it**
3. Security group — add inbound rules:
   - SSH → Port 22 → My IP
   - Custom TCP → Port 8000 → Anywhere (0.0.0.0/0)
4. Storage: **25 GB** minimum (image is ~2.5 GB)
5. Click **Launch Instance**

### 2.2 Install Docker on EC2

SSH into the instance and run:

```bash
ssh -i gemma-key.pem ubuntu@<EC2_PUBLIC_IP>

sudo apt update
sudo apt install docker.io -y
sudo systemctl start docker
sudo systemctl enable docker
sudo usermod -aG docker ubuntu

# Log out and back in
exit
ssh -i gemma-key.pem ubuntu@<EC2_PUBLIC_IP>

# Verify
docker --version
```

Repeat for the second EC2 instance.

---

## Step 3 — Store SSH Key in SSM Parameter Store

CodeBuild needs your .pem key to SSH into EC2.

1. Go to **AWS Console → Systems Manager → Parameter Store → Create parameter**
2. Fill in:
   - Name: `/gemma/ec2-ssh-key`
   - Tier: Standard
   - Type: **SecureString**
   - Value: open your `gemma-key.pem` file, **copy the entire contents** and paste
3. Click **Create parameter**

---

## Step 4 — Create IAM Role for CodeBuild

1. Go to **IAM → Roles → Create role**
2. Trusted entity: **AWS Service → CodeBuild**
3. Attach these policies:
   - `AmazonSSMReadOnlyAccess`
   - `CloudWatchLogsFullAccess`
4. Role name: `CodeBuildGemmaRole`
5. Click **Create role**

---

## Step 5 — Create CodeBuild Project

1. Go to **CodeBuild → Build projects → Create build project**
2. Settings:
   - Project name: `gemma-deploy`
   - Source: GitHub → connect → select your repo → branch `main`
   - Environment:
     - OS: Amazon Linux 2023
     - Runtime: Standard
     - Image: `aws/codebuild/standard:7.0`
     - Service role: **existing** → `CodeBuildGemmaRole`
   - Buildspec: **Use a buildspec file** (reads buildspec.yml from repo)
3. Environment variables:

   | Name | Value |
   |------|-------|
   | `DOCKERHUB_IMAGE` | `yourname/gemma-app` |
   | `IMAGE_TAG` | `latest` |
   | `EC2_HOST` | `dev EC2 IP` |
   | `ENVIRONMENT` | `dev` |

4. Click **Create build project**

---

## Step 6 — Create CodePipeline

1. Go to **CodePipeline → Create pipeline**
2. Name: `gemma-pipeline` → Next

### Stage 1 — Source
- Provider: GitHub (Version 2)
- Connect to GitHub → select repo → branch: `main`
- Detection: GitHub webhooks
- Next

### Stage 2 — Deploy to Dev
- Provider: **AWS CodeBuild**
- Project name: `gemma-deploy`
- Environment variable overrides:

  | Name | Value |
  |------|-------|
  | `EC2_HOST` | `<DEV EC2 IP>` |
  | `ENVIRONMENT` | `dev` |

- Next

### Stage 3 — Manual Approval
- Add stage → name: `Approve-Prod`
- Add action → provider: **Manual approval**
- Done

### Stage 4 — Deploy to Prod
- Add stage → name: `Deploy-Prod`
- Add action → provider: **AWS CodeBuild**
- Project: `gemma-deploy`
- Environment variable overrides:

  | Name | Value |
  |------|-------|
  | `EC2_HOST` | `<PROD EC2 IP>` |
  | `ENVIRONMENT` | `prod` |

- Done

3. Click **Create pipeline**

---

## How to Deploy After Code Changes

```bash
# 1. Make your changes

# 2. Rebuild image with model inside
docker build -t yourname/gemma-app:latest .

# 3. Push to Docker Hub
docker push yourname/gemma-app:latest

# 4. Push code to GitHub → pipeline auto-triggers
git add . && git commit -m "update" && git push
```

Pipeline runs → deploys to Dev → you approve → deploys to Prod.

---

## Access Your App

- Dev:  `http://<DEV_EC2_IP>:8000`
- Prod: `http://<PROD_EC2_IP>:8000`

---

## Useful EC2 Commands (if you ever need to check)

```bash
# Is container running?
docker ps

# View logs
docker logs gemma

# Live logs
docker logs -f gemma
```

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| CodeBuild SSH fails | Check /gemma/ec2-ssh-key in SSM has full .pem content |
| Port 8000 not opening | Check EC2 Security Group inbound rule for port 8000 |
| Docker pull fails on EC2 | Make Docker Hub image is public |
| Model not loading | Confirm gemma.gguf was in ./model/ when you ran docker build |
