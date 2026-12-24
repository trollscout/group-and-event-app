import {
  api,
  Card,
  Choice,
  ChoiceGroup,
  Initials,
  Loaded,
  Notice,
  Page,
  Row,
  read,
  rootRoute,
  Tabs,
  Tag,
} from "@core";
import { queryOptions, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createRoute } from "@tanstack/react-router";
import { useState } from "react";

export const arrivalsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/stations/arrivals",
  component: ArrivalsPage,
});

const getArrivals = () => read(api.GET("/api/stations/arrivals"));
type Visit = Awaited<ReturnType<typeof getArrivals>>[number];
type Tick = { turn: number; member_no: number; name: string; here: boolean };

// Reads about someone are recorded, so coming back to the window should not count as another one.
export const programmeQuery = queryOptions({
  queryKey: ["stations"],
  queryFn: () => read(api.GET("/api/stations")),
  refetchOnWindowFocus: false,
});
const arrivalsQuery = queryOptions({
  queryKey: ["stations", "arrivals"],
  queryFn: getArrivals,
  refetchOnWindowFocus: false,
});

/** Who comes to the viewer's stations, round by round, for a station leader or the camp management. */
function ArrivalsPage() {
  const programme = useQuery(programmeQuery);
  const arrivals = useQuery(arrivalsQuery);
  return (
    <Page title="Vilka som har kommit" back={{ label: "Stationer", to: "/stations" }}>
      <Loaded query={programme} failed="Stationerna gick inte att hämta.">
        {({ rounds }) => (
          <Loaded query={arrivals} failed="Listan gick inte att hämta, eller så leder du ingen station.">
            {(visits) => <Rounds rounds={rounds} visits={visits} />}
          </Loaded>
        )}
      </Loaded>
    </Page>
  );
}

function Rounds({ rounds, visits }: { rounds: string[]; visits: Visit[] }) {
  const [turn, setTurn] = useState("0");
  // Several can be on their way at once, and `save` itself only tells of the latest.
  const [failed, setFailed] = useState<Tick[]>([]);
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: ({ turn, member_no, here }: Tick) =>
      read(
        api.PUT("/api/stations/arrivals/{turn}/{member_no}", {
          params: { path: { turn, member_no } },
          body: { here },
        }),
      ),
    // Changed here rather than fetched again, since every read is recorded.
    onSuccess: (_, tick) => {
      queryClient.setQueryData(arrivalsQuery.queryKey, (old) => old?.map((visit) => ticked(visit, tick)));
      setFailed((old) => without(old, tick));
    },
    onError: (_, tick) => setFailed((old) => [...without(old, tick), tick]),
  });
  const now = visits.filter((visit) => String(visit.turn) === turn);
  const onlyOne = new Set(visits.map((visit) => visit.station)).size === 1;
  return (
    <>
      {failed.length > 0 && (
        <Notice tone="danger" alert>
          Det gick inte att spara {failed.map((tick) => `${tick.name} (${rounds[tick.turn]})`).join(", ")}.
          Försök igen.
        </Notice>
      )}
      <Tabs
        label="Pass"
        tabs={rounds.map((starts, at) => ({ id: String(at), label: starts }))}
        current={turn}
        onChoose={setTurn}
      >
        <Card>
          {now.length === 0 && "Ingen by kommer den här gången."}
          {now.map((visit) => (
            // Folded for the camp management, who has them all. A key per round, so each opens on its own.
            <Row
              key={`${turn} ${visit.station}`}
              leading={<Initials name={visit.station} />}
              trailing={<HowMany visit={visit} />}
              open={onlyOne}
              details={<TickOff visit={visit} onTick={save.mutate} />}
            >
              <strong>{visit.station}</strong>
              <small>
                {visit.village}, {visit.leader} leder
              </small>
            </Row>
          ))}
        </Card>
      </Tabs>
    </>
  );
}

const without = (ticks: Tick[], { turn, member_no }: Tick) =>
  ticks.filter((tick) => tick.turn !== turn || tick.member_no !== member_no);

const ticked = (visit: Visit, { turn, member_no, here }: Tick): Visit =>
  visit.turn !== turn
    ? visit
    : {
        ...visit,
        participants: visit.participants.map((p) => (p.member_no === member_no ? { ...p, here } : p)),
      };

function HowMany({ visit: { participants } }: { visit: Visit }) {
  const here = participants.filter((participant) => participant.here).length;
  return (
    <Tag tone={here === participants.length ? "positive" : "caution"}>
      {here} av {participants.length}
    </Tag>
  );
}

function TickOff({ visit, onTick }: { visit: Visit; onTick: (tick: Tick) => void }) {
  return (
    <ChoiceGroup legend="Är på plats">
      {visit.participants.map(({ member_no, name, group, here }) => (
        <Choice
          key={member_no}
          type="checkbox"
          label={name}
          description={group}
          checked={here}
          onChange={(event) => onTick({ turn: visit.turn, member_no, name, here: event.target.checked })}
        />
      ))}
    </ChoiceGroup>
  );
}
