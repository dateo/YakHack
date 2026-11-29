# YakHack audio storage on a Synology NAS

Runs SeaweedFS on the NAS with only its S3 API, so YakHack keeps episode audio there instead of on the laptop (`STORAGE_BACKEND=s3`). It's the same SeaweedFS version as the local stack.

**Needs:** DSM 7.2 or later with Container Manager (Intel/AMD or ARM64 models), and a shared folder for the data, e.g. `docker`.

## 1. Make the access key

On any machine with `openssl`:

```
ACCESS=$(openssl rand -hex 20); SECRET=$(openssl rand -hex 32)
sed -e "s/REPLACE_WITH_ACCESS_KEY/$ACCESS/" -e "s/REPLACE_WITH_SECRET_KEY/$SECRET/" docker/synology/s3.json.example > s3.json
echo "S3_ACCESS_KEY=$ACCESS"; echo "S3_SECRET_KEY=$SECRET"     # for YakHack, step 4
```

The key may only use the bucket `yakhack` (`Read:yakhack`, `Write:yakhack` and so on), including creating it. Keep `s3.json` out of git; `docker/synology/s3.json` is ignored.

## 2. Create the project on the NAS

1. In File Station, create `/docker/yakhack-s3` and upload `docker-compose.yml` (from this folder) and your `s3.json` into it.
2. Container Manager → Project → Create:
   - **Name:** `yakhack-s3`
   - **Path:** `/volume1/docker/yakhack-s3`
   - **Source:** "Use existing docker-compose.yml"
3. Start it. The container `yakhack-s3` should turn healthy within a minute. Data lives in `/docker/yakhack-s3/data`.

## 3. HTTPS through DSM's reverse proxy

Control Panel → Login Portal → Advanced → Reverse Proxy → Create:

| | Source | Destination |
|---|---|---|
| Protocol | HTTPS | HTTP |
| Hostname | `s3.<your-nas>` (a name that resolves to the NAS) | `localhost` |
| Port | 443 | 8333 |

Then, under Control Panel → Security → Certificate, assign a certificate to `s3.<your-nas>`: Let's Encrypt, or the NAS's own. In the DSM firewall, allow port 8333 only from the NAS itself, or not at all from outside, so the S3 API is reached only through HTTPS.

## 4. Point YakHack at it

In the repo, copy `docker/storage.env.example` to `docker/storage.env` (git-ignored) and fill it in:

```
STORAGE_BACKEND=s3
S3_ENDPOINT=https://s3.<your-nas>
S3_BUCKET=yakhack
S3_ACCESS_KEY=<from step 1>
S3_SECRET_KEY=<from step 1>
# S3_CA_BUNDLE=/path/to/nas-ca.pem    # only for a self-signed NAS certificate
```

Start YakHack without the local SeaweedFS:

```
set -a; . docker/local.env; . docker/storage.env; set +a
docker compose -f docker/docker-compose.local.yml up -d opensearch keycloak
venv/bin/python api_server.py
```

YakHack creates the bucket on first start. Processing should show **Audio storage: S3 storage connected: bucket yakhack**. Upload an episode; the file then appears under `/docker/yakhack-s3/data`, stored as SeaweedFS volume files rather than plain MP3s.

## Check from the command line (optional)

```
aws --endpoint-url https://s3.<your-nas> s3 ls s3://yakhack/          # with the key from step 1
```

## Moving audio from the local SeaweedFS

Episodes refer to their audio as `<podcast>/<file>`, so copy with the same keys. Example with rclone, after configuring both endpoints as remotes `local` and `nas`:

```
rclone sync local:yakhack nas:yakhack --progress
```

## Troubleshooting

- **"S3 storage at … could not be reached":** wrong hostname, reverse proxy rule, or certificate. A self-signed certificate needs `S3_CA_BUNDLE`.
- **"Access to bucket 'yakhack' was refused":** the key in `storage.env` doesn't match `s3.json`, or `s3.json` was changed without restarting the project.
- **"Bucket 'yakhack' does not exist … could not be created":** the key lacks `Admin:yakhack`. Create the bucket with the aws command above, or fix `s3.json`.
- **Uploads stop at a certain size:** check the reverse proxy for a body size limit. YakHack sends large files in 8 MB parts, so the limit must allow at least that.

## Backups

Include `/docker/yakhack-s3` in Hyper Backup. Stop the project first, or back up from a snapshot (Snapshot Replication), so the volume files are consistent.
