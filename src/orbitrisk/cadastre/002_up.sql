-- Add dated municipal boundaries without rewriting any existing snapshot.
ALTER TABLE orbitrisk.source_release DROP CONSTRAINT source_release_layer_check;
ALTER TABLE orbitrisk.source_release ADD CONSTRAINT source_release_layer_check
    CHECK (layer IN ('batiments','parcelles','communes'));
