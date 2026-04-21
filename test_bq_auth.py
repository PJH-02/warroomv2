import os
import sys

# We need to test if the local machine has valid Application Default Credentials for BigQuery

try:
    import google.auth
    from google.auth.transport.requests import Request as GoogleAuthRequest
    
    BIGQUERY_SCOPE = "https://www.googleapis.com/auth/bigquery.readonly"
    
    # Attempt to get default credentials
    credentials, project_id = google.auth.default(scopes=[BIGQUERY_SCOPE])
    
    # Check project ID fallback
    if not project_id:
        project_id = os.getenv("WARROOM_GDELT_BIGQUERY_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
        
    if not credentials:
        print("RESULT: MISSING CREDENTIALS")
    elif not project_id:
        print("RESULT: MISSING PROJECT ID")
    else:
        try:
            credentials.refresh(GoogleAuthRequest())
            print(f"RESULT: SUCCESS (Project: {project_id})")
            print(f"Token acquired. Length: {len(credentials.token)}")
        except Exception as refresh_err:
            print(f"RESULT: REFRESH FAILED - {refresh_err}")

except ImportError as e:
    print(f"RESULT: IMPORT ERROR - {e}")
except Exception as e:
    print(f"RESULT: GENERIC ERROR - {e}")
