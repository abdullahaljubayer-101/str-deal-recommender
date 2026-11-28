import { redirect } from "next/navigation";
import { api } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function Home() {
  const clients = await api.clients();
  redirect(`/clients/${clients[0]?.id ?? "C-01"}`);
}
