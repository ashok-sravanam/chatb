# GitHub Setup Guide

Follow these steps to upload your code to GitHub:

## Step 1: Install Git

1. Download Git for Windows from: https://git-scm.com/download/win
2. Run the installer and follow the setup wizard
3. **Important**: During installation, make sure to select "Git from the command line and also from 3rd-party software"
4. After installation, **restart your terminal/PowerShell**

## Step 2: Verify Git Installation

Open PowerShell and run:
```powershell
git --version
```

If you see a version number, Git is installed correctly!

## Step 3: Configure Git (First time only)

Set your name and email (use your GitHub email):
```powershell
git config --global user.name "Your Name"
git config --global user.email "your.email@example.com"
```

## Step 4: Initialize Git Repository

Navigate to your project folder and run:
```powershell
cd C:\Users\Administrator\Desktop\Ashok_Chatbot
git init
```

## Step 5: Add All Files

```powershell
git add .
```

## Step 6: Create Initial Commit

```powershell
git commit -m "Initial commit: Local RAG chatbot with Ollama"
```

## Step 7: Create GitHub Repository

1. Go to https://github.com and sign in (or create an account)
2. Click the "+" icon in the top right → "New repository"
3. Name your repository (e.g., "Ashok_Chatbot" or "Local-RAG-with-Ollama")
4. **DO NOT** initialize with README, .gitignore, or license (we already have files)
5. Click "Create repository"

## Step 8: Connect Local Repository to GitHub

After creating the repository, GitHub will show you commands. Use these:

```powershell
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git
git branch -M main
git push -u origin main
```

Replace `YOUR_USERNAME` and `YOUR_REPO_NAME` with your actual GitHub username and repository name.

## Alternative: Using GitHub Desktop

If you prefer a GUI:
1. Download GitHub Desktop: https://desktop.github.com/
2. Sign in with your GitHub account
3. File → Add Local Repository
4. Select your project folder
5. Publish repository to GitHub

## Troubleshooting

- **If Git is not recognized**: Make sure you restarted PowerShell after installing Git
- **If you get authentication errors**: You may need to use a Personal Access Token instead of password
  - Go to GitHub Settings → Developer settings → Personal access tokens → Generate new token
  - Use the token as your password when pushing

## What's Excluded from Git

The `.gitignore` file I created excludes:
- Virtual environments (`venv/`, `rag/`)
- Database files (`*.db`, `chroma_db/`)
- Cache files (`cache/`)
- Python cache (`__pycache__/`)
- Environment variables (`.env`)
- And other temporary files



