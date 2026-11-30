import { ExpenseReport, type ExpenseParams } from "@/app/expenses/report";
import { requireAdminHost } from "@/lib/admin";

export default async function CRMExpenses({
  searchParams,
}: {
  searchParams: Promise<ExpenseParams>;
}) {
  await requireAdminHost();
  return <ExpenseReport params={await searchParams} admin />;
}
