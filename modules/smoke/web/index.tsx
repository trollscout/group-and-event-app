import { api, Loaded, Page, ParticipantsIcon, read, rootRoute, type WebModule } from "@core";
import { useQuery } from "@tanstack/react-query";
import { createRoute } from "@tanstack/react-router";

const smokeRoute = createRoute({ getParentRoute: () => rootRoute, path: "/smoke", component: Smoke });

function Smoke() {
  const rows = useQuery({ queryKey: ["smoke"], queryFn: () => read(api.GET("/api/smoke")) });
  return (
    <Page title="Test">
      <Loaded query={rows} failed="Gick inte att hämta.">
        {({ rows }) => <p>Rader: {rows}</p>}
      </Loaded>
    </Page>
  );
}

const smoke: WebModule = { name: "smoke", routes: [smokeRoute], icon: <ParticipantsIcon /> };

export default smoke;
