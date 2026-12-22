import { HealthIcon, type WebModule } from "@core";
import { myAnswersRoute } from "./MyAnswers";
import { troopAnswersRoute } from "./TroopAnswers";
import "./food_health.css";

const foodHealth: WebModule = {
  name: "food_health",
  routes: [myAnswersRoute, troopAnswersRoute],
  icon: <HealthIcon />,
};

export default foodHealth;
