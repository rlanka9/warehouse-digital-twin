# v51.2B.8.9.1 — Remove Storage Type from physical Spatial Builder

- Storage Type is displayed only as bin metadata/composition.
- Physical profile is keyed by zone + aisle, never by storage type.
- Mixed storage types on one aisle share the same physical rack/aisle profile.
- Mapping CSV rack identity is zone + aisle + side; storage type remains a separate bin attribute.
- Legacy storage-profile API remains for backward compatibility with old saved projects, but the current product UI no longer uses it.
