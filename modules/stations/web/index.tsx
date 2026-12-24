import { api, Card, Notice, Page, ParticipantsIcon, Row, read, rootRoute, type WebModule } from "@core";
import { useQuery } from "@tanstack/react-query";
import { createRoute } from "@tanstack/react-router";

const stationsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/stations",
  component: Stations,
});

function Stations() {
  const stations = useQuery({ queryKey: ["stations"], queryFn: () => read(api.GET("/api/stations")) });
  if (stations.isPending) return <Page title="Stationer">{null}</Page>;
  if (!stations.data)
    return (
      <Page title="Stationer">
        <Notice tone="danger" alert>
          Stationerna gick inte att hämta.
        </Notice>
      </Page>
    );
  return (
    <Page title="Stationer">
      <Card title="Lördag">
        {stations.data.map(({ name, place, starts, leader }) => (
          <Row key={name} leading={<strong>{starts}</strong>}>
            <strong>{name}</strong>
            <small>
              {place}, {leader}
            </small>
          </Row>
        ))}
      </Card>
    </Page>
  );
}

const stations: WebModule = { name: "stations", routes: [stationsRoute], icon: <ParticipantsIcon /> };

export default stations;
