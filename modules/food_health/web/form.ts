import { api, read } from "@core";
import { useQuery } from "@tanstack/react-query";

/** The questions, which change only with a new version of the app. */
export const useFoodHealthForm = () =>
  useQuery({
    queryKey: ["food_health", "form"],
    queryFn: () => read(api.GET("/api/food_health/form")),
    staleTime: Number.POSITIVE_INFINITY,
  });
