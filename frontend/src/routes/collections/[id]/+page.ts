import { redirect } from "@sveltejs/kit";
import type { PageLoad } from "./$types";

export const load: PageLoad = async ({ params }) => {
  redirect(302, `/view/${params.id}?type=collection`);
};
