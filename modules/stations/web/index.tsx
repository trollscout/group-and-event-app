import { api, Card, Loaded, Page, ParticipantsIcon, Row, read, rootRoute, type WebModule } from "@core";
import { useQuery } from "@tanstack/react-query";
import { createRoute } from "@tanstack/react-router";

const stationsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/stations",
  component: Stations,
});

function Stations() {
  const stations = useQuery({ queryKey: ["stations"], queryFn: () => read(api.GET("/api/stations")) });
  return (
    <Page title="Stationer">
      <Loaded query={stations} failed="Stationerna gick inte att hämta.">
        {(found) => (
          <Card title="Lördag">
            {found.map(({ name, place, starts, leader }) => (
              <Row key={name} leading={<strong>{starts}</strong>}>
                <strong>{name}</strong>
                <small>
                  {place}, {leader}
                </small>
              </Row>
            ))}
          </Card>
        )}
      </Loaded>
    </Page>
  );
}

const stations: WebModule = { name: "stations", routes: [stationsRoute], icon: <ParticipantsIcon /> };

export default stations;
