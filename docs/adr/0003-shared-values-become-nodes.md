# Values shared across Traces become nodes, not properties

A value becomes a Shared Entity node when it recurs across Traces and someone would ask "which Traces share X?" or "group by X". That covers Model, Tool, User, Release, Environment and the other labels in the design's graph model. These links between Traces are what separate the graph from a list of Trace trees, so we accept more labels and more Adapter mapping work in exchange. Per-Span measurements and text stay as properties. New labels are added when a Schema Gap shows up, not in advance.
