import { HubApi } from "./api/hub";
import { MockApi } from "./api/mock";
import { modules } from "./modules";
import { start } from "./start";

// Without a server the page plays with demo data. Another backend is one more class that follows api/api.ts.
void start(modules, (config) => config.app.api === "hub" ? new HubApi().ready() : new MockApi(config));
