import { HealthIcon, type WebModule } from "@core";
import { campRoute } from "./Camps";
import { myAnswersRoute } from "./MyAnswers";
import { troopAnswersRoute } from "./TroopAnswers";
import "./food_health.css";

const foodHealth: WebModule = {
  name: "food_health",
  routes: [myAnswersRoute, troopAnswersRoute, campRoute],
  icon: <HealthIcon />,
};

export default foodHealth;
