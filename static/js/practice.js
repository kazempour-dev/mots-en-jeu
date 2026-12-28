import { connectAccents } from "./accents.js";
import { WordOrder } from "./word-order.js";

const input = document.querySelector("#text-answer");
if (input) connectAccents(input);

const root = document.querySelector("[data-word-order]");
if (root) {
  const order = new WordOrder(root);
  order.start([...root.querySelectorAll("[data-bank] button")].map((button) => button.textContent));
  // An incomplete sentence is refused by the server with a clear message.
  root.closest("form").addEventListener("submit", (event) => {
    event.target.elements.answer.value = order.places.join(",");
  });
}
