## Migration Script

The goal of this script is to migrate issue data from an on-prem version to SaaS Sentry. 

For this script to run, please make sure you have the following env variables:
- `ON_PREM_AUTH_TOKEN`
- `ON_PREM_URL`
- `ON_PREM_ORG_NAME`
- `ON_PREM_PROJECT_NAME`
- `SAAS_AUTH_TOKEN`
- `SAAS_ORG_NAME`
- `SAAS_PROJECT_NAME`
- `SAAS_PROJECT_DSN`
- `SAAS_URL`

Run `bash install.sh` to check python version as well as create virtual environment

Go into the virtual env by running `source venv/bin/activate`

Run `bash run.sh` to start the migration process.

**NOTE:** The auth token will need the following permissions:
- `issue&event:admin` 
- `project:admin`
- `org:admin`
- `member:read`


### How it works:
---
Given a list of `issue IDs` or a `start` and `end` time range, the script will fetch issues from an on-prem instance, normalize them and create the issues in the SaaS org. The script follow these steps:

1. Read CLI arguments or env variables to define criteria to fetch issues. See more in [Script Arguments](#script-arguments)
2. Fetch issues from the on-prem instance based on the defined criteria.
3. Generate new payload from issue data and stack trace normalization based on the data expected in the [Store endpoint](https://develop.sentry.dev/sdk/store/)
4. Get issue-level data from on-prem issues such as:
	- Issue `firstSeen`
	- Issue `lastSeen`
	- Issue `assignee` 
	- Linked JIRA tickets
5. Send the created payload (new SaaS issue) to Sentry using the [Store endpoint](https://develop.sentry.dev/sdk/store/)
6. Batch newly created issues
7. Update batches with the issue-level data gathered in step 4

The script will output logs in 2 places:
1. The terminal
2. It will create a log file with the current date as the name where information will be printed (If the script is run using the `--dry-run` flag, the payload output will only be printed to the file) 

**NOTE:** To migrate over issue assignee information, the script assumes that you are using the same SCIM provider in both your on-prem and SaaS instances. Or in other words, the email of the issue assignee is the same in both on-prem and SaaS.

### Script Arguments
---
The script will accept different CLI arguments at the time of calling `main.py`. Arguments like:

- `--dry-run` -> Runs the script in dry-mode. Events will not be sent to SaaS but it will print the payload that was generated
- `--help` -> Prints help log - It will print out all the CLI arguments that are available
- `--comments` -> Also migrate each issue's historical comments (see [Migrating comments](#migrating-comments))
- `--sync-grouping` -> Copy the on-prem project's grouping configuration to the SaaS project before replaying issues (see [Syncing grouping configuration](#syncing-grouping-configuration))

There are 2 ways that you can specify the criteria that are used to fetch issues from an on-prem instance:

1. Specify arguments via the CLI when you run the `main.py` script. Arguments like:
	- `--issues` = A list of issues that will be fetched from an on-prem instance. (E.g `--issues 1,2,3`)
	- `--start` = (`YYYY-mm-dd`) ISO Start date when issues are going to be fetched from an on-prem instance - This value can't be older than 90 days (If this argument is specified, then the `--end` argument has to also be specified)
	- `--end` = (`YYYY-mm-dd`) ISO End date when issues are going to be fetched from an on-prem instance. (If this argument is specified, then the `--start` argument has to also be specified)
	
	**NOTE:** If you specify all possible arguments (`--issues`, `--start`, `--end`), then the value from the `--issues` argument will overwrite the others.

2. Specify variables in an `.env` file:
	- `ISSUES` = A list of issues that will be fetched from an on-prem instance.
	- `START` = (`YYYY-mm-dd`) ISO start date when issues are going to be fetched from an on-prem instance. (If this argument is specified, then the `END` argument has to also be specified)
	- `END` = (`YYYY-mm-dd`) ISO end date when issues are going to be fetched from an on-prem instance. (If this argument is specified, then the `START` argument has to also be specified)

**NOTE:** Values specified via the CLI will overwrite values specified in an `.env` file

### Migrating comments
---
When the `--comments` flag is passed, the script fetches each on-prem issue's comments (`GET /issues/{id}/comments/`) and recreates them on the corresponding SaaS issue (`POST /issues/{id}/comments/`).

**Important limitation:** The Sentry API does **not** allow setting a comment's author or timestamp. Any comment created through the API is attributed to the owner of `SAAS_AUTH_TOKEN` and stamped with the time it was created. This is enforced server-side (the note endpoint hard-codes the author to the authenticated user and the create serializer accepts no author/timestamp fields), so it cannot be worked around through the public API.

To avoid losing that information, the script preserves provenance in the comment body. Each migrated comment looks like:

```
[Migrated from self-hosted — originally by jane@acme.com on 2024-03-12T14:02:00Z]

<the original comment text>
```

Notes:
- Comments are migrated oldest-first so they read chronologically.
- Migration is idempotent: before posting, the script checks existing SaaS comments and skips any whose body already matches, so re-running won't create duplicates.
- If exact author/timestamp fidelity is a hard requirement, it is not achievable via the public API - raise it with the Sentry import/relocation team.
- Combined with `--dry-run`, nothing is written to SaaS; instead the script lists every comment (with its provenance-prefixed body) that would be migrated, reading on-prem only.

### Syncing grouping configuration
---
When the `--sync-grouping` flag is passed, the script copies **project-level** grouping configuration from the on-prem project to the SaaS project **before** issues are replayed, so replayed events group the same way they did on-prem. This is a one-time project setting, not per-issue data.

Applied automatically (via `PUT /projects/{org}/{project}/`):
- `fingerprintingRules` (project option `sentry:fingerprinting_rules`)
- `groupingEnhancements` (project option `sentry:grouping_enhancements`)

Surfaced in the logs but **not** applied automatically:
- `groupingConfig` / `secondaryGroupingConfig` (the grouping algorithm version). Forcing the SaaS grouping algorithm to an older version can change how events group and is generally discouraged, so review these manually if you need to match them.

Combined with `--dry-run`, nothing is written to SaaS; instead the script lists which grouping settings would be migrated.

**Not covered:** UI-side merges are intentionally out of scope. A merge destroys the child groups (the survivor just carries multiple hashes), the script only replays one event per issue, and merges only apply to error-type issues - so they cannot be faithfully reproduced by this script. Track that separately if needed.

## Things to look out for

- If you are migrating over issue assignee information, make sure that the team or person assigned to a ticket in the on-prem instance also exists on SaaS
- Might be a good idea to turn spike protection off while the script runs. This is because Sentry might drop some events if the volume ingested goes over the average consumed.
