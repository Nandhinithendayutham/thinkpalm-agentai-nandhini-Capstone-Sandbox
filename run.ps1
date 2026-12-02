# Helper for Windows PowerShell.  Usage:  .\run.ps1 <setup|ui|analyze|demo|test>
param([Parameter(Position = 0)][string]$Task = "help")

switch ($Task) {
    "setup" {
        python -m venv .venv
        .\.venv\Scripts\python.exe -m pip install --upgrade pip
        .\.venv\Scripts\pip.exe install -r requirements.txt
        if (-not (Test-Path .env)) { Copy-Item .env.example .env }
        Write-Host "Done. Activate with: .\.venv\Scripts\Activate.ps1"
    }
    "ui"      { streamlit run ui/app.py }
    "analyze" { taas analyze requirements/login_prd.docx }
    "demo"    { taas demo requirements/login_prd.docx --runs 2 }
    "test"    { pytest }
    default   { Write-Host "Tasks: setup | ui | analyze | demo | test" }
}
