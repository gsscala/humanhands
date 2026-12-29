#!/bin/sh
# Put the version of the latest release into the catalog, which the website and the MCP
# registry are made from. In the repository it has a placeholder.
set -eu
catalog=site/ai-catalog.json
tag=$(gh release view --repo gsscala/humanhands --json tagName --jq .tagName)
echo "$tag" | grep -Eqx 'v[0-9]+[.][0-9]+[.][0-9]+'
jq --arg version "${tag#v}" '
  .entries[].data |= (.version = $version | .packages[].version = $version)
' "$catalog" > "$catalog.new"
mv "$catalog.new" "$catalog"
echo "The catalog has version ${tag#v}."
