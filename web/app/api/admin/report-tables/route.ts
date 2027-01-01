/**
 * Every table of one bank's reports and how it was read, for the report panel
 * of /admin/coverage. One small object in R2, asked for when a report is opened.
 */
import { requireAdminOr403 } from "@/app/lib/admin-auth";
import { getTableLists } from "@/app/lib/report-dataset";

export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  const gate = await requireAdminOr403();
  if ("response" in gate) return gate.response;
  const bank = new URL(req.url).searchParams.get("bank") ?? "";
  if (!/^[A-Z0-9]{2,12}$/.test(bank)) return Response.json({ error: "Name one bank." }, { status: 400 });
  const lists = await getTableLists(bank);
  return lists
    ? Response.json({ lists }, { headers: { "Cache-Control": "private, max-age=300" } })
    : Response.json({ error: "There is no table list for this bank yet." }, { status: 404, headers: { "Cache-Control": "private, no-store" } });
}
