# Step 9: Deploy the Flask app on App Engine

Run these in **Google Cloud Shell** (console.cloud.google.com, `>_` icon at the top right) inside the DB-GROUP2 project.

## What you need from Ziyue (Step 8)
- The VM's **internal IP**, for example `10.128.0.5`
- The VM's region (the doc uses `us-central1`)
- The `studyapp` MySQL user's password
- MySQL `bind-address` set to the VM's internal IP (or `0.0.0.0`) and a `studyapp@'10.8.0.%'` user with SELECT on `study_room_db`

## 1. Upload the code
In Cloud Shell, open the ⋮ menu, choose Upload, pick `phase3-webapp.zip`, then run:
```
unzip phase3-webapp.zip -d phase3-webapp && cd phase3-webapp
gcloud config set project db-group2-513800
```

## 2. Turn on APIs and create App Engine (one time only)
```
gcloud services enable appengine.googleapis.com cloudbuild.googleapis.com vpcaccess.googleapis.com secretmanager.googleapis.com
gcloud app create --region=us-central
```
(App Engine's `us-central` is the same place as `us-central1`.)

## 3. Private network path to the VM
```
gcloud compute networks vpc-access connectors create group2-connector \
  --region=us-central1 --network=default --range=10.8.0.0/28
gcloud compute firewall-rules create allow-mysql-from-appengine \
  --network=default --allow=tcp:3306 --source-ranges=10.8.0.0/28
```
The VM (group2phase3sql, us-west1-b, 10.138.0.2) is on the `default` network. The network is global, so a us-central1 connector can still reach it.

## 4. Store the DB password in Secret Manager
```
printf 'THE_PASSWORD' | gcloud secrets create group2-db-password --data-file=-
gcloud secrets add-iam-policy-binding group2-db-password \
  --member="serviceAccount:db-group2-513800@appspot.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```

## 4b. Flask secret key (signs the login cookie)
The key is made by `openssl` and goes straight into Secret Manager, so nobody sees it:
```
openssl rand -hex 32 | gcloud secrets create flask-secret-key --data-file=-
gcloud secrets add-iam-policy-binding flask-secret-key \
  --member="serviceAccount:db-group2-513800@appspot.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```

## 5. Deploy (app.yaml already has the project ID and VM IP)
```
gcloud app deploy app.yaml
gcloud app browse
```

## 6. Screenshots for the report
- **E4:** App Engine > Services/Versions page, plus the homepage at the live URL
- **E5:** `https://<your-url>/health` showing `"database": "reachable"`
- **E6:** VPC connector (Serverless VPC access page) and the firewall rule

If `/health` returns 503, run `gcloud app logs tail` to see the real error.
