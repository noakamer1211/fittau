#!/bin/bash
# Redeploy FITTAU code to the existing Azure web app. Run in Azure Cloud Shell.
# Usage: BRANCH=main bash redeploy.sh   (default branch: deploy-azure)
set -e
RG="fittau-rg"; APP_NAME="${APP_NAME:-fittau-group21}"; BRANCH="${BRANCH:-deploy-azure}"
rm -rf ~/fittau && git clone -q -b "$BRANCH" https://github.com/noakamer1211/fittau.git ~/fittau && cd ~/fittau
git archive --format=zip -o /tmp/fittau.zip HEAD
az webapp deploy -g "$RG" -n "$APP_NAME" --src-path /tmp/fittau.zip --type zip -o none
echo "Redeployed branch $BRANCH to https://$APP_NAME.azurewebsites.net"
