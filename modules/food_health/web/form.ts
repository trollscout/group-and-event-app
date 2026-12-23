import { ApiError, api, read } from "@core";
import { useQuery } from "@tanstack/react-query";

/** The questions, which change only with a new version of the app. */
export const useFoodHealthForm = () =>
  useQuery({
    queryKey: ["food_health", "form"],
    queryFn: () => read(api.GET("/api/food_health/form")),
    staleTime: Number.POSITIVE_INFINITY,
  });

/** The back-end said no, rather than failed or could not be reached. React Query keeps what it fetched before
 * when a new fetch fails. That helps where the connection is bad, but someone who is refused now, such as a
 * former leader, should not go on reading. */
export const refused = (error: unknown) => error instanceof ApiError && error.status < 500;
