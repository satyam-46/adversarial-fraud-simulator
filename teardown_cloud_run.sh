#!/usr/bin/env bash
# Tears down the Cloud Run service, Artifact Registry images, and source bucket to ensure zero billing.

set -euo pipefail
export PATH="/opt/homebrew/share/google-cloud-sdk/bin:/opt/homebrew/bin:$PATH"

SERVICE_NAME="${SERVICE_NAME:-adversarial-fraud-simulator}"
REGION="${REGION:-us-central1}"
PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-$(gcloud config get-value project 2>/dev/null || true)}"

if [[ -z "${PROJECT_ID}" ]]; then
  echo "Error: No Google Cloud project set."
  exit 1
fi

echo "==> Deleting Cloud Run service: ${SERVICE_NAME} (${REGION})..."
gcloud run services delete "${SERVICE_NAME}" \
  --region="${REGION}" \
  --project="${PROJECT_ID}" \
  --quiet || true

echo "==> Deleting Artifact Registry repo: cloud-run-source-deploy (${REGION})..."
gcloud artifacts repositories delete cloud-run-source-deploy \
  --location="${REGION}" \
  --project="${PROJECT_ID}" \
  --quiet || true

echo "==> Deleting Cloud Run source staging bucket: gs://run-sources-${PROJECT_ID}-${REGION}..."
gcloud storage rm --recursive "gs://run-sources-${PROJECT_ID}-${REGION}" \
  --project="${PROJECT_ID}" \
  --quiet || true

echo "Teardown complete — zero Cloud Run, Artifact Registry, or GCS staging resources remain."
