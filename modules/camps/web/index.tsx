import { ParticipantsIcon, type WebModule } from "@core";
import { campRoute, campsRoute, newCampRoute } from "./Camps";

const camps: WebModule = {
  name: "camps",
  routes: [campsRoute, newCampRoute, campRoute],
  icon: <ParticipantsIcon />,
};

export default camps;
