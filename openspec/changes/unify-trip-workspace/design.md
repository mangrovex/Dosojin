## Design

Use `planned_start` and `planned_end` across both flows. A delivered native trip remains active until closed; delay stops counting at delivery or historical arrival. Resolve carriers to their partner so one filter can match either flow. Show the existing delivered timestamp and pending POD count on native rows.

Keep ORM access rules and company domains. The two menu entries point to one action; users see only trips they can already read. The rows provide the matching form ID. The historical API and the dispatch board retain their existing scope.
