// The result of a practice.
import { celebrate, celebrateOnce } from "./live/feast.js";
import { connectMotion } from "./motion.js";

const card = document.querySelector("#feast");
celebrateOnce(card, card.dataset.id);
connectMotion(card.querySelector("[data-motion-button]"), {
  onChange: (isMoving) => isMoving && celebrate(card),
});
