# Tickets

`tickets.csv` is the backlog for this service. Import it into a Linear workspace with Linear's command line importer.

## Import

1. Create a free workspace at https://linear.app and a team to hold the tickets.
2. Create a personal API key under Settings, Security and access.
3. Run the importer:

   ```bash
   npx @linear/import
   ```

4. Paste the API key, choose the "Linear (CSV export)" option, give it the path to `tickets.csv` and pick your team.

You need to be a workspace admin, which you are in a workspace you created.

## Columns

| Column | Notes |
| --- | --- |
| Title | Ticket title |
| Description | Markdown. The first line says who asked for it. |
| Priority | Urgent, High, Medium or Low |
| Status | Every ticket starts in Todo |
| Labels | Bug or Feature |

If the importer asks how to map a status or label it does not recognise, map it to the closest one in your team.

To start again, delete the import under Settings, Import/Export and run it a second time.
