import { Card, Initials, Loaded, Page, ParticipantsIcon, Row, rootRoute, type WebModule } from "@core";
import { useQuery } from "@tanstack/react-query";
import { createRoute } from "@tanstack/react-router";
import { arrivalsRoute, programmeQuery } from "./Arrivals";

const stationsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/stations",
  component: Stations,
});

function Stations() {
  const programme = useQuery(programmeQuery);
  return (
    <Page title="Stationer">
      <Loaded query={programme} failed="Stationerna gick inte att hämta.">
        {({ stations, rounds, village, visits, leads_a_station }) => (
          <>
            {leads_a_station && (
              <Card>
                <Row leading={<ParticipantsIcon />} to="/stations/arrivals">
                  <strong>Vilka som har kommit</strong>
                  <small>Pricka av dem som är på plats</small>
                </Row>
              </Card>
            )}
            {village && (
              <Card title={`${village} på lördag`}>
                {visits.map(({ starts, station }) => (
                  <Row key={starts} leading={<strong>{starts}</strong>}>
                    <strong>{station.name}</strong>
                    <small>{station.place}</small>
                  </Row>
                ))}
              </Card>
            )}
            <Card title="Alla stationer" aside={`Börjar ${rounds.join(", ")}`}>
              {stations.map(({ name, place }) => (
                <Row key={name} leading={<Initials name={name} />}>
                  <strong>{name}</strong>
                  <small>{place}</small>
                </Row>
              ))}
            </Card>
          </>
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
  routes: [stationsRoute, arrivalsRoute],
  icon: <ParticipantsIcon />,
  startCard: StationsCard,
};

export default stations;
