#!/usr/bin/env bash
# One-command Google Cloud Run deployment script for Adversarial Fraud Simulator.
# Configures SSE streaming timeout, session affinity (for stateful Canary sign-off), and Gemini API key.

set -euo pipefail
export PATH="/opt/homebrew/share/google-cloud-sdk/bin:/opt/homebrew/bin:$PATH"

SERVICE_NAME="${SERVICE_NAME:-adversarial-fraud-simulator}"
REGION="${REGION:-us-central1}"
PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-$(gcloud config get-value project 2>/dev/null || true)}"

if [[ -z "${PROJECT_ID}" ]]; then
  echo "Error: No Google Cloud project set. Run: gcloud config set project YOUR_PROJECT_ID"
  exit 1
fi

# Load GEMINI_API_KEY from .env if not already exported in shell
if [[ -z "${GEMINI_API_KEY:-}" && -f ".env" ]]; then
  GEMINI_API_KEY="$(grep -E '^GEMINI_API_KEY=' .env | head -n1 | cut -d'=' -f2- | tr -d '[:space:]"'\''')"
fi

if [[ -z "${GEMINI_API_KEY:-}" ]]; then
  echo "Error: GEMINI_API_KEY is empty. Add it to .env or export GEMINI_API_KEY=..."
  exit 1
fi

echo "==> Enabling required Cloud Run & Cloud Build APIs on project: ${PROJECT_ID}"
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  --project "${PROJECT_ID}"

echo "==> Building & deploying ${SERVICE_NAME} to Cloud Run (${REGION})..."
gcloud run deploy "${SERVICE_NAME}" \
  --quiet \
  --source . \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --platform managed \
  --allow-unauthenticated \
  --port 8080 \
  --cpu 2 \
  --memory 1Gi \
  --timeout 600 \
  --concurrency 20 \
  --min-instances 0 \
  --max-instances 3 \
  --session-affinity \
  --cpu-boost \
  --set-env-vars "GEMINI_API_KEY=${GEMINI_API_KEY}"

SERVICE_URL="$(gcloud run services describe "${SERVICE_NAME}" --project "${PROJECT_ID}" --region "${REGION}" --format 'value(status.url)')"
echo ""
echo "=========================================================="
echo "Deployed Live URL: ${SERVICE_URL}"
echo "Health Check:      ${SERVICE_URL}/api/health"
echo "=========================================================="
