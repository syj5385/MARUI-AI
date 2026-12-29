CREATE TABLE skill_settings (
    owner_id TEXT NOT NULL REFERENCES skill_catalogs(owner_id) ON DELETE CASCADE,
    skill_id TEXT NOT NULL,
    settings TEXT NOT NULL CHECK(json_valid(settings)),
    PRIMARY KEY (owner_id, skill_id)
);
-- Never transfer preferences to a different skill with the same display name.
CREATE TRIGGER remove_uninstalled_skill_settings AFTER UPDATE OF skills ON skill_catalogs
WHEN EXISTS (SELECT 1 FROM skill_settings WHERE owner_id=OLD.owner_id)
BEGIN
    DELETE FROM skill_settings
    WHERE owner_id=OLD.owner_id
      AND EXISTS (SELECT 1 FROM json_each(OLD.skills) WHERE json_extract(value,'$.id')=skill_settings.skill_id)
      AND NOT EXISTS (SELECT 1 FROM json_each(NEW.skills) WHERE json_extract(value,'$.id')=skill_settings.skill_id);
END;
