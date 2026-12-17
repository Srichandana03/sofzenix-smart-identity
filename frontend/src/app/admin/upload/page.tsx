import { redirect } from "next/navigation";

/** The retired "Upload Visiting Card" address: clients are now added with the manual form. */
export default function Page() {
  redirect("/admin/clients/new");
}
