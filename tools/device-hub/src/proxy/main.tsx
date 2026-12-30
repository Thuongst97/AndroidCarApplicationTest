import { ProxyApi } from "../api/hub";
import { start } from "../start";
import { modules, Status } from "./pages";

// The window of the proxy, the app in the tray of each member. `npm run build:proxy` puts it into the Go program.
void start(modules, () => new ProxyApi().ready(), [{ module: "devices" }, { module: "settings", aside: true }], Status);
