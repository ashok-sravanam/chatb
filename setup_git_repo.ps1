# Git Repository Setup Script
# Run this AFTER installing Git and restarting PowerShell

Write-Host "Setting up Git repository..." -ForegroundColor Green

# Check if Git is installed
try {
    $gitVersion = git --version
    Write-Host "Git found: $gitVersion" -ForegroundColor Green
} catch {
    Write-Host "ERROR: Git is not installed or not in PATH!" -ForegroundColor Red
    Write-Host "Please install Git from https://git-scm.com/download/win and restart PowerShell" -ForegroundColor Yellow
    exit 1
}

# Initialize Git repository
Write-Host "`nInitializing Git repository..." -ForegroundColor Cyan
git init

# Add all files
Write-Host "Adding files to Git..." -ForegroundColor Cyan
git add .

# Check if there are any changes to commit
$status = git status --porcelain
if ($status) {
    Write-Host "Creating initial commit..." -ForegroundColor Cyan
    git commit -m "Initial commit: Local RAG chatbot with Ollama"
    Write-Host "`n✓ Repository initialized and committed!" -ForegroundColor Green
} else {
    Write-Host "No changes to commit." -ForegroundColor Yellow
}

Write-Host "`nNext steps:" -ForegroundColor Yellow
Write-Host "1. Create a new repository on GitHub.com" -ForegroundColor White
Write-Host "2. Run these commands (replace with your GitHub username and repo name):" -ForegroundColor White
Write-Host "   git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git" -ForegroundColor Cyan
Write-Host "   git branch -M main" -ForegroundColor Cyan
Write-Host "   git push -u origin main" -ForegroundColor Cyan
Write-Host "`nSee GITHUB_SETUP.md for detailed instructions." -ForegroundColor Yellow



