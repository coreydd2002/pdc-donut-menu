# Paradise Donut Co. — serverless menu

Prototype for the AWS Serverless group project.

| Folder | What's in it |
|---|---|
| `template.yaml` | SAM (IaC): S3 bucket + CloudFront, DynamoDB table, Python Lambda, HTTP API |
| `src/app.py` | Lambda (Python 3.13). `GET /stores` and `GET /stores/{store}/items`, both DynamoDB **Query** |
| `frontend/` | `index.html`, donut images, `config.js` (written by the pipeline) |
| `data/items.json` | Stores and their donuts. Edit and push to change the menu |
| `scripts/seed.py` | Loads `items.json` into DynamoDB (run by the pipeline) |
| `.github/workflows/deploy.yml` | GitHub Actions pipeline: deploy stack → upload site → load data → refresh CloudFront |
| `tools/make_images.py` | Draws the donut images (original artwork) |

## Table design
- `pk = STORE#<store>`, `sk = ITEM#<donut>`: one row per donut per store. A donut sold at two stores is stored twice.
- `pk = STORE#<store>`, `sk = META`: store name, location, currency.
- `pk = STORES`, `sk = STORE#<store>`: the list of stores for the store picker.

Loading a store's menu is one Query on `pk = STORE#<store>`.

## Deploy
Push to `main`. The pipeline prints the live URL at the end of the run.
