import type { PageLoad } from "./$types";
import { getCollection } from "$lib/api/collections";
import { error } from "@sveltejs/kit";

export const load: PageLoad = async ({ params }) => {
  try {
    const collection = await getCollection(params.id);
    return {
      collection,
    };
  } catch (err) {
    throw error(404, {
      message: "Collection not found",
    });
  }
};
