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

/** What is on the start page, once another module has a card there too. */
const StationsCard = () => (
  <Card title="Stationer">
    <Row leading={<ParticipantsIcon />} to="/stations">
      <strong>Lördagens stationer</strong>
      <small>När de börjar och var de är</small>
    </Row>
  </Card>
);

const stations: WebModule = {
  name: "stations",
  routes: [stationsRoute],
  icon: <ParticipantsIcon />,
  startCard: StationsCard,
};

export default stations;
