#!/bin/bash
# FITTAU - Azure setup script. Run in Azure Cloud Shell (Bash).
# Creates: resource group, MySQL Flexible Server + DB, loads SQL, Web App (F1 free) with env settings.
set -e

# ---- settings ----
LOCATION="${LOCATION:-northeurope}"        # change if your student subscription blocks this region
RG="fittau-rg"
SUFFIX="${SUFFIX:-$RANDOM}"                 # makes names globally unique
DB_SERVER="${DB_SERVER:-fittau-db-$SUFFIX}"   # set DB_SERVER to reuse an existing server
DB_ADMIN="fittauadmin"
DB_NAME="fittau"
APP_NAME="fittau-$SUFFIX"
BRANCH="deploy-azure"
read -s -p "Choose a DB admin password (8+ chars, upper+lower+digit): " DB_PASS; echo

echo ">> Registering providers (first time only)"
az provider register --namespace Microsoft.DBforMySQL --wait
az provider register --namespace Microsoft.Web --wait

echo ">> Resource group"
az group create -n "$RG" -l "$LOCATION" -o none

if az mysql flexible-server show -g "$RG" -n "$DB_SERVER" -o none 2>/dev/null; then
  echo ">> MySQL server $DB_SERVER exists - setting new admin password"
  az mysql flexible-server update -g "$RG" -n "$DB_SERVER" --admin-password "$DB_PASS" -o none
else
echo ">> MySQL server (takes ~10 minutes)"
az mysql flexible-server create -g "$RG" -n "$DB_SERVER" -l "$LOCATION" \
  --admin-user "$DB_ADMIN" --admin-password "$DB_PASS" \
  --tier Burstable --sku-name Standard_B1ms --storage-size 32 --version 8.0.21 \
  --public-access 0.0.0.0 --yes -o none
az mysql flexible-server db create -g "$RG" -s "$DB_SERVER" -d "$DB_NAME" \
  --charset utf8mb4 --collation utf8mb4_unicode_ci -o none
fi

echo ">> Code"
rm -rf ~/fittau
git clone -q -b "$BRANCH" https://github.com/noakamer1211/fittau.git ~/fittau
cd ~/fittau

echo ">> Loading schema.sql and data.sql"
DB_HOST="$DB_SERVER.mysql.database.azure.com"
mysql -h "$DB_HOST" -u "$DB_ADMIN" -p"$DB_PASS" --ssl --default-character-set=utf8mb4 "$DB_NAME" < sql/schema.sql
mysql -h "$DB_HOST" -u "$DB_ADMIN" -p"$DB_PASS" --ssl --default-character-set=utf8mb4 "$DB_NAME" < sql/data.sql
mysql -h "$DB_HOST" -u "$DB_ADMIN" -p"$DB_PASS" --ssl "$DB_NAME" -e "SHOW TABLES;"

echo ">> Web app: create, configure, then deploy code"
PLAN="fittau-plan"
az appservice plan create -g "$RG" -n "$PLAN" -l "$LOCATION" --is-linux --sku "${SKU:-F1}" -o none
az webapp create -g "$RG" -p "$PLAN" -n "$APP_NAME" --runtime "PYTHON:3.12" -o none
az webapp config appsettings set -g "$RG" -n "$APP_NAME" -o none --settings \
  DB_HOST="$DB_HOST" DB_USER="$DB_ADMIN" DB_PASSWORD="$DB_PASS" DB_NAME="$DB_NAME" \
  TZ="Asia/Jerusalem" SCM_DO_BUILD_DURING_DEPLOYMENT=true
az webapp config set -g "$RG" -n "$APP_NAME" -o none \
  --startup-file "gunicorn --bind=0.0.0.0 --timeout 600 app:app"
az webapp up -g "$RG" -n "$APP_NAME" -p "$PLAN" -l "$LOCATION" --runtime "PYTHON:3.12" -o none

echo
echo "DONE. Site: https://$APP_NAME.azurewebsites.net"
echo "Logs:  az webapp log tail -g $RG -n $APP_NAME"
