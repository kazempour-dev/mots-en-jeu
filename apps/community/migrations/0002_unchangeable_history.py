from django.db import migrations

# Even a mistake in the code or a careless command cannot rewrite the history.
FUNCTIONS = """
CREATE FUNCTION community_refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'The history of the community never changes (%)', TG_TABLE_NAME
        USING ERRCODE = 'integrity_constraint_violation';
END $$;

CREATE FUNCTION community_refuse_own_vote() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM community_proposal WHERE id = NEW.proposal_id AND author_id = NEW.voter_id
    ) THEN
        RAISE EXCEPTION 'Nobody votes for their own proposal'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER community_vote_not_own BEFORE INSERT ON community_vote
    FOR EACH ROW EXECUTE FUNCTION community_refuse_own_vote();
"""
TABLES = ["content", "contentpicture", "version", "vote"]


def trigger(table: str) -> str:
    return (
        f"CREATE TRIGGER community_{table}_unchangeable BEFORE UPDATE OR DELETE "
        f"ON community_{table} FOR EACH ROW EXECUTE FUNCTION community_refuse_change();"
    )


REVERSE = [
    *(f"DROP TRIGGER community_{table}_unchangeable ON community_{table};" for table in TABLES),
    "DROP TRIGGER community_vote_not_own ON community_vote;",
    "DROP FUNCTION community_refuse_own_vote();",
    "DROP FUNCTION community_refuse_change();",
]


class Migration(migrations.Migration):
    dependencies = [("community", "0001_initial")]

    operations = [
        migrations.RunSQL("\n".join([FUNCTIONS, *map(trigger, TABLES)]), "\n".join(REVERSE)),
    ]
