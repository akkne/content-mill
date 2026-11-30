import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { fetchCurrentUser } from "@/lib/backend";
import { accessCookie } from "@/lib/session";
import { AppShell } from "../app-shell";
import { ExpenseReport, type ExpenseParams } from "./report";

export default async function ExpensesPage({
  searchParams,
}: {
  searchParams: Promise<ExpenseParams>;
}) {
  const token = (await cookies()).get(accessCookie)?.value;
  const user = token && (await fetchCurrentUser(token));
  if (!user) redirect("/login");
  return (
    <AppShell userName={user.display_name} section="Расходы">
      <main>
        <ExpenseReport params={await searchParams} />
      </main>
    </AppShell>
  );
}
