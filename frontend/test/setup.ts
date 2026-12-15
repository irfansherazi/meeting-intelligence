import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach } from "vitest";
import { setViewport } from "./helpers";

// jsdom does no layout and may lack the modal <dialog> API. These stand-ins cover what the components call;
// real focus trapping and scrolling are the browser's job and are checked in a browser, not here.
Element.prototype.scrollIntoView ??= () => undefined;
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
  this.setAttribute("open", "");
  this.querySelector<HTMLElement>("button, [href], input, textarea")?.focus();
};
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
  this.removeAttribute("open");
};

// axe probes the canvas to detect icon fonts; jsdom has none and would log a warning each time.
HTMLCanvasElement.prototype.getContext = () => null;

beforeEach(() => setViewport(1440));
afterEach(cleanup);
