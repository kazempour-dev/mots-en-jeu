"""The open community: what members can do, and what somebody hostile cannot."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.test import Client
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.accounts.registration import erase_account
from apps.community.domain.differences import compare_texts
from apps.community.domain.rules import link_problem
from apps.community.models import (
    Comment,
    Content,
    HiddenBy,
    Item,
    Objection,
    Proposal,
    SeriousReport,
    Version,
    Vote,
)
from apps.community.selectors import practice_items
from apps.community.services import moderation, writing
from apps.community.services.quizzes import add_to_quiz
from apps.community.services.writing import Writing
from apps.core.errors import BusinessError
from apps.core.models import BlockedWord
from apps.core.selectors import get_site_settings
from apps.core.wording import wording_problems
from apps.games.domain.modes import Mode
from apps.games.services.hosting import create_game
from apps.questions.models import Collection, MediaFile, Question, Status, Topic
from apps.quizzes import services as quiz_services
from tests.conftest import PASSWORD, sign_in
from tests.factories import (
    add_file,
    create_references,
    make_draft,
    make_image,
    make_question,
    make_quiz,
)

pytestmark = pytest.mark.django_db
HATE = SeriousReport.Reason.HATE


@pytest.fixture(autouse=True)
def _mail_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    def submit(job: Any, *args: Any, **kwargs: Any) -> None:
        job(*args, **kwargs)

    monkeypatch.setattr("apps.accounts.emails.background_sender.submit", submit)


def member(name: str, *, days: int = 30, role: Role = Role.CONTRIBUTOR) -> User:
    user = User.objects.create_user(f"{name}@example.test".lower(), name, PASSWORD, role)
    user.public_name, user.community_since = name, timezone.now()
    user.two_steps_offered_at = timezone.now()
    user.created_at = timezone.now() - timedelta(days=days)
    user.save()
    return user


@pytest.fixture
def author(db: None) -> User:
    return member("Autrice")


@pytest.fixture
def others(db: None) -> list[User]:
    return [member(f"Membre {letter}") for letter in "ABCD"]


def write(statement: str = "Question communauté", **changes: Any) -> Writing:
    values = {"level": "A1", "topic": Topic.objects.get(name="Articles")}
    draft = make_draft(statement=statement, **changes)
    return Writing(**values, draft=draft)  # type: ignore[arg-type]


def resource(**changes: Any) -> Writing:
    values: dict[str, Any] = {
        "level": "A1",
        "topic": Topic.objects.get(name="Articles"),
        "title": "Titre test",
        "text": "Un texte assez long pour être utile à tout le monde.",
    }
    return Writing(**(values | changes))


@pytest.fixture
def item(author: User) -> Item:
    return writing.publish(write(), author=author)


def refused(action: Callable[[], Any]) -> str:
    with pytest.raises(BusinessError) as error, transaction.atomic():
        action()
    return str(error.value)


def form_data(**changes: str) -> dict[str, str]:
    return {
        "level": "A1",
        "topic": str(Topic.objects.get(name="Articles").pk),
        "statement": "Question par le formulaire",
        "choice_1": "Choix A",
        "choice_2": "Choix B",
        "correct_choice": "2",
        "time_limit": "20",
        "rights": "on",
    } | changes


# Publishing


def test_publish_a_question_with_the_form(author: User) -> None:
    client = sign_in(author)
    page = client.get("/communaute/nouveau/qcm/").text
    for absent in ('type="file"', "Licence", "audio"):
        assert absent not in page
    assert "Cochez cette case" in client.post("/communaute/nouveau/qcm/", form_data(rights="")).text
    page = client.post("/communaute/nouveau/qcm/", form_data(), follow=True).text
    assert "Communauté – non vérifiée" in page
    assert "Autrice" in page
    assert author.email not in page
    assert Item.objects.get().content.correct_choice == 2
    assert "Question par le formulaire" in client.get("/communaute/").text


@pytest.mark.parametrize("kind", ["qcm_image", "texte", "ordre", "ressource"])
def test_publish_every_kind(author: User, admin_user: User, kind: str) -> None:
    client = sign_in(author)
    data = form_data(
        answers="Je\nmange\nune\npomme",
        title="Les articles",
        text="On dit « le » devant un nom masculin, et « la » devant un nom féminin.",
        link="https://fr.wikipedia.org/wiki/Article",
    )
    for number in range(1, 5):
        picture = add_file(
            admin_user, "image", make_image(size=(40, 30 + number)), name=f"Image {number}.png"
        )
        MediaFile.objects.filter(pk=picture.pk).update(is_shared=True)
        data[f"picture_{number}"] = str(picture.pk)
    page = client.post(f"/communaute/nouveau/{kind}/", data, follow=True).text
    assert "publié" in page
    item = Item.objects.get()
    assert item.content.kind == kind
    if kind == "ressource":
        assert 'rel="nofollow noopener noreferrer ugc"' in page
        assert "<strong>fr.wikipedia.org</strong>" in page
        assert client.get(f"/communaute/{item.pk}/essayer/").status_code == 302
        return
    assert client.get(f"/communaute/{item.pk}/essayer/").status_code == 200
    answer = {"qcm_image": "2", "texte": "mange"}.get(kind)
    if answer:
        assert "Juste" in client.post(f"/communaute/{item.pk}/essayer/", {"answer": answer}).text


def test_automatic_checks_run_without_the_form(author: User, teacher: User) -> None:
    BlockedWord.objects.get_or_create(word="zut")
    private = add_file(teacher, "image", make_image())
    cases = [
        write(correct_choice=None),
        write(correct_choice=4),
        write(choices=("Pareil", "Pareil")),
        write(statement=""),
        write(statement="x" * 501),
        write(statement="Quel gros zut !"),
        write(statement="Écris à moi@example.ch"),
        write(statement="Appelle le 079 123 45 67"),
        write(explanation="Voir www.example.test"),
        write(statement="<script>alert(1)</script>"),
        write(statement="Texte \u202eretourné"),
        Writing("A1", Topic.objects.get(name="Articles"), draft=make_draft(), image=private),
        resource(text="Trop court"),
        resource(link="http://fr.wikipedia.org/"),
        resource(link="https://example.test/"),
    ]
    for case in cases:
        refused(lambda case=case: writing.publish(case, author=author))  # type: ignore[misc]
    assert not Item.objects.exists()
    assert not Content.objects.exists()


def test_no_duplicate_even_with_other_capitals(author: User, others: list[User]) -> None:
    writing.publish(write("Le chat est noir"), author=author)
    again = write("  LE CHAT est noir !! ")
    assert "identique" in refused(lambda: writing.publish(again, author=others[0]))


def test_daily_limits(author: User) -> None:
    new = member("Nouveau", days=1)
    for user, limit in ((new, 3), (author, 10)):
        for number in range(limit):
            writing.publish(write(f"{user.pk} {number}"), author=user)
        assert "limite" in refused(lambda user=user: writing.publish(write("Autre"), author=user))  # type: ignore[misc]
    Item.objects.filter(author=new).update(created_at=timezone.now() - timedelta(days=1, hours=1))
    site = get_site_settings()
    site.items_first_week = 1
    site.save()
    writing.publish(write("Le lendemain"), author=new)
    assert "limite de 1" in refused(lambda: writing.publish(write("Encore"), author=new))


def test_one_switch_stops_every_publication(
    item: Item, author: User, others: list[User], admin_user: User
) -> None:
    proposal = writing.propose(item.pk, write("Mieux"), reason="Test", by=others[0])
    site = get_site_settings()
    site.publishing_is_open = False
    site.save()
    for action in (
        lambda: writing.publish(write("Autre"), author=author),
        lambda: writing.correct(item.pk, write("Autre"), reason="Test", by=author),
        lambda: writing.propose(item.pk, write("Autre"), reason="Test", by=others[1]),
        lambda: writing.vote(proposal.pk, by=others[1]),
        lambda: writing.accept(proposal.pk, by=author),
        lambda: moderation.write_comment(item.pk, "Bonjour", by=author),
    ):
        assert "arrêtées" in refused(action)
    assert "sont arrêtées" in sign_in(author).get("/communaute/").text
    # Reports still arrive.
    moderation.report_serious(item, reason=HATE, text="", by=others[1])


def test_nothing_is_written_before_the_rules_are_accepted(item: Item, teacher: User) -> None:
    client = sign_in(teacher)
    assert client.get(f"/communaute/{item.pk}/").status_code == 200
    assert client.get("/communaute/nouveau/qcm/").headers["Location"] == "/communaute/adhesion/"
    assert "règles" in refused(lambda: moderation.write_comment(item.pk, "Bonjour", by=teacher))
    assert "Lisez les règles" in client.post("/communaute/adhesion/", {"public_name": "Prof"}).text
    assert (
        "utilise déjà"
        in client.post("/communaute/adhesion/", {"public_name": "autrice", "rules": "on"}).text
    )
    client.post("/communaute/adhesion/", {"public_name": "Prof du mardi", "rules": "on"})
    teacher.refresh_from_db()
    writing.publish(write("Par un enseignant"), author=teacher)
    page = sign_in(member("Lecteur")).get("/communaute/").text
    # The real name of a teacher is never public.
    assert "Prof du mardi" in page
    assert teacher.name not in page
    # Keeping the same name is possible.
    client.post("/communaute/adhesion/", {"public_name": "Prof du mardi", "rules": "on"})


# Corrections and history


def test_author_corrects_and_restores(item: Item, author: User) -> None:
    writing.correct(item.pk, write("Question corrigée"), reason="Faute", by=author)
    writing.restore(item.pk, 1, reason="C'était mieux", by=author)
    item.refresh_from_db()
    versions = list(item.versions.all())
    assert [version.number for version in versions] == [3, 2, 1]
    assert versions[0].content_id == versions[2].content_id
    assert versions[0].restored_from == versions[2]
    page = sign_in(author).get(f"/communaute/{item.pk}/historique/").text
    assert "<del>communauté</del><ins>corrigée</ins>" in page
    assert "Reprend la version 1" in page
    same = write()
    assert "Rien n'a changé" in refused(
        lambda: writing.correct(item.pk, same, reason="Rien", by=author)
    )


def test_votes_apply_a_correction(item: Item, author: User, others: list[User]) -> None:
    proposer, first, second, _ = others
    proposal = writing.propose(
        item.pk, write("Question meilleure"), reason="Plus clair", by=proposer
    )
    page = sign_in(first).get(f"/communaute/{item.pk}/").text
    assert "<ins>meilleure</ins>" in page
    writing.vote(proposal.pk, by=first)
    item.refresh_from_db()
    assert item.content.statement == "Question communauté"
    writing.vote(proposal.pk, by=second)
    item.refresh_from_db()
    assert item.content.statement == "Question meilleure"
    assert item.current is not None
    assert item.current.author == proposer
    page = sign_in(author).get(f"/communaute/{item.pk}/historique/").text
    assert "par les votes" in page
    assert "Membre B, Membre C" in page


def test_author_or_administrator_decides_alone(
    item: Item, author: User, others: list[User], admin_user: User
) -> None:
    first = writing.propose(item.pk, write("Un"), reason="Test", by=others[0])
    late = writing.propose(item.pk, write("Deux"), reason="Test", by=others[1])
    writing.accept(first.pk, by=author)
    late.refresh_from_db()
    # It was written for a text that no longer exists.
    assert late.status == Proposal.Status.OUTDATED
    assert "plus en attente" in refused(lambda: writing.vote(late.pk, by=others[2]))
    third = writing.propose(item.pk, write("Trois"), reason="Test", by=others[1])
    assert "administrateur" in refused(lambda: writing.refuse(third.pk, by=author))
    admin_user.public_name, admin_user.community_since = "Alma", timezone.now()
    admin_user.save()
    writing.refuse(third.pk, by=admin_user)
    fourth = writing.propose(item.pk, write("Quatre"), reason="Test", by=others[1])
    writing.withdraw(fourth.pk, by=others[1])
    fourth.refresh_from_db()
    assert fourth.status == Proposal.Status.WITHDRAWN


def test_false_votes(item: Item, author: User, others: list[User]) -> None:
    proposer, voter, blocked, last = others
    proposal = writing.propose(item.pk, write("Fausse"), reason="Test", by=proposer)
    assert "propre" in refused(lambda: writing.vote(proposal.pk, by=proposer))
    recent = [member(f"Faux {n}", days=6) for n in range(3)]
    for account in recent:
        assert "7 jours" in refused(lambda account=account: writing.vote(proposal.pk, by=account))  # type: ignore[misc]
    writing.vote(proposal.pk, by=blocked)
    User.objects.filter(pk=blocked.pk).update(is_active=False)
    writing.vote(proposal.pk, by=voter)
    assert "déjà voté" in refused(lambda: writing.vote(proposal.pk, by=voter))
    item.refresh_from_db()
    # The vote of a blocked account no longer counts.
    assert item.content.statement == "Question communauté"
    for account in (proposer, last):
        refused(lambda account=account: writing.accept(proposal.pk, by=account))  # type: ignore[misc]
        refused(
            lambda account=account: writing.correct(  # type: ignore[misc]
                item.pk, write("Pirate"), reason="Test", by=account
            )
        )
        refused(lambda account=account: writing.restore(item.pk, 1, reason="x", by=account))  # type: ignore[misc]
    # The database refuses it too.
    with pytest.raises(IntegrityError), transaction.atomic():
        Vote.objects.create(proposal=proposal, voter=proposer)


def test_history_cannot_be_rewritten(item: Item, author: User, others: list[User]) -> None:
    proposal = writing.propose(item.pk, write("Mieux"), reason="Test", by=others[0])
    writing.vote(proposal.pk, by=others[1])
    for model, change in (
        (Content, {"statement": "Falsifié"}),
        (Version, {"reason": "Falsifiée"}),
        (Vote, {"voter": others[2]}),
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            model.objects.update(**change)
    with pytest.raises(IntegrityError), transaction.atomic():
        Vote.objects.all()._raw_delete("default")


def test_deleted_account_leaves_no_name(item: Item, author: User, others: list[User]) -> None:
    writing.correct(item.pk, write("Deuxième"), reason="Test", by=author)
    moderation.write_comment(item.pk, "Mon commentaire", by=author)
    email = author.email
    erase_account(author.pk, by=author)
    client = sign_in(others[0])
    for url in ("/communaute/", f"/communaute/{item.pk}/", f"/communaute/{item.pk}/historique/"):
        page = client.get(url).text
        assert "Compte supprimé" in page
        assert "Autrice" not in page
        assert email not in page


# Objections and reports


def test_three_objections_remove_a_question_from_practice(
    item: Item, author: User, others: list[User]
) -> None:
    def is_practised() -> bool:
        return practice_items("A1").filter(pk=item.pk).exists()

    wrong = Objection.WRONG_ANSWER
    for voter in others[:2]:
        moderation.write_comment(item.pk, "La réponse est A.", by=voter, objection=wrong)
    # One person counts once, and the author cannot object.
    assert "déjà une objection" in refused(
        lambda: moderation.write_comment(item.pk, "Encore", by=others[0], objection=wrong)
    )
    refused(lambda: moderation.write_comment(item.pk, "Moi", by=author, objection=wrong))
    moderation.write_comment(item.pk, "Niveau", by=others[0], objection=Objection.LEVEL)
    assert is_practised()
    moderation.write_comment(item.pk, "Non, A.", by=others[2], objection=wrong)
    assert not is_practised()
    client = sign_in(others[3])
    assert "Réponse contestée" in client.get(f"/communaute/{item.pk}/").text
    assert client.get(f"/communaute/{item.pk}/essayer/").status_code == 302
    # A change that does not touch the answer is not a correction.
    writing.correct(item.pk, write(explanation="Voilà."), reason="Explication", by=author)
    assert not is_practised()
    writing.correct(item.pk, write(correct_choice=1), reason="Réponse", by=author)
    assert is_practised()


def test_two_serious_reports_hide_at_once(
    item: Item,
    others: list[User],
    admin_user: User,
    mailoutbox: list[Any],
    django_capture_on_commit_callbacks: Any,
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        moderation.report_serious(item, reason=HATE, text="", by=others[0])
    assert "déjà signalé" in refused(
        lambda: moderation.report_serious(item, reason=HATE, text="", by=others[0])
    )
    reader = sign_in(others[3])
    assert reader.get(f"/communaute/{item.pk}/").status_code == 200
    with django_capture_on_commit_callbacks(execute=True):
        moderation.report_serious(item, reason=HATE, text="", by=others[1])
    item.refresh_from_db()
    assert item.hidden_because == HiddenBy.REPORTS
    for url in ("", "historique/", "essayer/", "modifier/", "signaler/"):
        assert reader.get(f"/communaute/{item.pk}/{url}").status_code == 404
    assert "Question communauté" not in reader.get("/communaute/").text
    assert len(mailoutbox) == 2
    assert mailoutbox[0].to == [admin_user.email]
    assert "Question communauté" not in mailoutbox[0].body
    refused(lambda: writing.propose(item.pk, write("x"), reason="Test", by=others[2]))

    admin = sign_in(admin_user)
    assert "Question communauté" in admin.get("/communaute/moderation/").text
    admin.post(f"/communaute/moderation/contenus/{item.pk}/", {"show": ""})
    assert reader.get(f"/communaute/{item.pk}/").status_code == 200
    # The same two people cannot hide the same text again.
    refused(lambda: moderation.report_serious(item, reason=HATE, text="", by=others[0]))


def test_false_reports_lose_their_weight(
    author: User, others: list[User], admin_user: User
) -> None:
    items = [writing.publish(write(f"Question {n}"), author=author) for n in range(6)]
    for target in items[:3]:
        for liar in others[:2]:
            moderation.report_serious(target, reason=HATE, text="", by=liar)
        moderation.show(target, by=admin_user)
    for liar in others[:2]:
        moderation.report_serious(items[3], reason=HATE, text="", by=liar)
    items[3].refresh_from_db()
    assert items[3].hidden_at is None
    moderation.report_serious(items[4], reason=HATE, text="", by=others[0])
    assert "beaucoup signalé" in refused(
        lambda: moderation.report_serious(items[5], reason=HATE, text="", by=others[0])
    )
    # Honest members still hide it.
    for honest in others[2:]:
        moderation.report_serious(items[3], reason=HATE, text="", by=honest)
    items[3].refresh_from_db()
    assert items[3].hidden_at


def test_comments_can_be_hidden(item: Item, others: list[User]) -> None:
    comment = moderation.write_comment(item.pk, "Une phrase méchante", by=others[0])
    refused(lambda: moderation.report_serious(comment, reason=HATE, text="", by=others[0]))
    for voter in others[1:3]:
        sign_in(voter).post(f"/communaute/commentaires/{comment.pk}/signaler/", {"reason": "hate"})
    page = sign_in(others[3]).get(f"/communaute/{item.pk}/").text
    assert "méchante" not in page
    assert "Commentaire masqué" in page


def test_administrator_hides_a_whole_account(
    item: Item, author: User, others: list[User], admin_user: User, owner: User
) -> None:
    comment = moderation.write_comment(item.pk, "Bonjour", by=author)
    admin = sign_in(admin_user)
    admin.post(f"/communaute/moderation/comptes/{author.pk}/masquer/")
    item.refresh_from_db()
    comment.refresh_from_db()
    assert item.hidden_because == HiddenBy.ACCOUNT
    assert comment.hidden_at
    # The author still sees why, in the list of the own contributions.
    assert "Masqué" in sign_in(author).get("/communaute/mes-contributions/").text
    assert admin.post(f"/communaute/moderation/comptes/{owner.pk}/masquer/").status_code == 404
    for action in (moderation.hide, moderation.show):
        refused(lambda action=action: action(item, by=others[0]))  # type: ignore[misc]


# Classes


def test_teacher_adds_the_version_on_the_screen(item: Item, author: User, teacher: User) -> None:
    quiz = make_quiz(teacher)
    client = sign_in(teacher)
    page = client.get(f"/communaute/{item.pk}/").text
    assert "✓ Bonne réponse" in page
    client.post(f"/communaute/{item.pk}/quiz/", {"quiz": quiz.pk, "number": 1})
    copy = quiz.items.get().question
    assert (copy.collection, copy.owner) == (Collection.COMMUNITY, teacher)
    assert copy.source_url.endswith(f"/communaute/{item.pk}/")
    assert "Autrice" not in copy.attribution

    writing.correct(item.pk, write("Changée après"), reason="Test", by=author)
    copy.refresh_from_db()
    assert copy.statement == "Question communauté"
    late = client.post(f"/communaute/{item.pk}/quiz/", {"quiz": quiz.pk, "number": 1}, follow=True)
    assert "vient de changer" in late.text
    page = client.get(f"/quiz/{quiz.pk}/").text
    assert "Communauté – non vérifiée" in page
    assert client.get(f"/questions/{copy.pk}/modifier/").status_code == 404
    game = create_game(quiz, teacher=teacher, mode=Mode.CLASSIQUE)
    assert game.questions.count() == 1


def test_community_stays_apart(item: Item, teacher: User, admin_user: User, client: Client) -> None:
    quiz, other = make_quiz(teacher), make_quiz(teacher)
    add_to_quiz(item.pk, number=1, quiz=quiz, teacher=teacher)
    picker = sign_in(teacher).get(f"/quiz/{other.pk}/ajouter/").text
    assert "Question communauté" not in picker
    assert "Question communauté" not in sign_in(admin_user).get("/questions/").text
    assert "pas encore de question" in client.post("/entrainement/", {"niveau": "A1"}).text
    # A colleague who copies the quiz has not seen the answer.
    colleague = member("Collègue", role=Role.TEACHER)
    quiz_services.share_quiz(quiz, [colleague.pk])
    assert quiz_services.copy_quiz(quiz, owner=colleague).items.count() == 0
    # Nobody fills the quiz of somebody else.
    refused(lambda: add_to_quiz(item.pk, number=1, quiz=quiz, teacher=colleague))


def test_teacher_publishes_a_copy_of_a_private_question(teacher: User, author: User) -> None:
    question = make_question(
        teacher, private=True, statement="Ma question", status=Status.PUBLISHED
    )
    teacher.public_name, teacher.community_since = "Prof", timezone.now()
    teacher.save()
    client = sign_in(teacher)
    assert "Publier une copie" in client.get(f"/questions/{question.pk}/").text
    url = f"/communaute/nouveau/qcm/?question={question.pk}"
    assert "Ma question" in client.get(url).text
    # Changing the number reveals nothing.
    assert "Ma question" not in sign_in(author).get(url).text
    client.post(url, form_data(statement="Ma question"))
    assert Item.objects.get().content.statement == "Ma question"
    question.refresh_from_db()
    assert question.collection == Collection.TEACHER


# Somebody hostile


def test_contributor_reaches_neither_the_bank_nor_the_classes(
    author: User, admin_user: User, teacher: User
) -> None:
    official = make_question(admin_user, statement="Officielle", status=Status.PUBLISHED)
    quiz = make_quiz(teacher, official)
    client = sign_in(author)
    for url in (
        f"/questions/{official.pk}/",
        f"/questions/{official.pk}/modifier/",
        f"/quiz/{quiz.pk}/",
        f"/quiz/{quiz.pk}/ajouter/",
        f"/quiz/{quiz.pk}/lancer/",
    ):
        assert client.get(url).status_code == 404, url
    for url in (
        "/questions/importer/",
        "/questions/medias/",
        "/classes/",
        "/aide/guide/",
        "/administration/utilisateurs/",
        "/administration/reglages/",
        "/communaute/moderation/",
        "/technique/",
    ):
        assert client.get(url).status_code == 403, url
    # Official questions are not community items, whatever the number in the address.
    for url in ("", "modifier/", "historique/", "signaler/"):
        assert client.get(f"/communaute/{official.pk + 10_000}/{url}").status_code == 404
    assert "Officielle" not in client.get("/communaute/?text=fficiell").text
    assert "Officielle" not in client.get(f"/communaute/nouveau/qcm/?question={official.pk}").text
    assert Question.objects.get(pk=official.pk).status == Status.PUBLISHED


def test_changed_identifiers(item: Item, author: User, others: list[User]) -> None:
    other = writing.publish(write("Une autre"), author=others[0])
    client = sign_in(others[1])
    writing.correct(other.pk, write("Une autre, corrigée"), reason="Test", by=others[0])
    for url in (
        f"/communaute/{item.pk}/versions/2/restaurer/",
        f"/communaute/{item.pk}/modifier/?version=2",
        "/communaute/corrections/999/",
        "/communaute/commentaires/999/signaler/",
    ):
        assert client.post(url, {"reason": "x", "accept": ""}).status_code == 404, url
    client.post(f"/communaute/{item.pk}/versions/1/restaurer/", {"reason": "x"})
    client.post(f"/communaute/{item.pk}/modifier/", form_data(statement="Pirate", reason="x"))
    item.refresh_from_db()
    # The form only made a proposal.
    assert item.content.statement == "Question communauté"
    assert Proposal.objects.get().author == others[1]
    comment = moderation.write_comment(item.pk, "Bonjour", by=author)
    for url in (
        f"/communaute/moderation/contenus/{item.pk}/",
        f"/communaute/moderation/commentaires/{comment.pk}/",
        f"/communaute/moderation/objections/{comment.pk}/fermer/",
        f"/communaute/moderation/comptes/{author.pk}/masquer/",
    ):
        assert client.post(url, {"hide": ""}).status_code == 403


def test_private_picture_of_a_teacher_cannot_be_chosen(author: User, teacher: User) -> None:
    private = add_file(teacher, "image", make_image(), name="Privée.png")
    client = sign_in(author)
    assert "Privée" not in client.get("/communaute/nouveau/qcm/").text
    page = client.post("/communaute/nouveau/qcm/", form_data(image=str(private.pk)))
    assert page.status_code == 200
    assert not Item.objects.exists()


def test_scripts_are_text(author: User, others: list[User]) -> None:
    """Even what the checks would miss is escaped on every page."""
    item = writing.publish(write('" onmouseover="x'), author=author)
    comment = moderation.write_comment(item.pk, "1 < 2 & 3 > 2 'x'", by=others[0])
    Comment.objects.filter(pk=comment.pk).update(text="<img src=x onerror=alert(1)>")
    client = sign_in(others[1])
    for url in ("/communaute/", f"/communaute/{item.pk}/", f"/communaute/{item.pk}/historique/"):
        page = client.get(url).text
        assert "<img src=x" not in page
        assert '" onmouseover="' not in page
    refused(lambda: moderation.write_comment(item.pk, "<b onclick=x>", by=others[0]))


@pytest.mark.parametrize(
    "link",
    [
        "javascript:alert(1)",
        "//fr.wikipedia.org/",
        "https://fr.wikipedia.org.example.test/",
        "https://example.test/?fr.wikipedia.org",
        "https://fr.wikipedia.org@example.test/",
        "https://user:pass@fr.wikipedia.org/",
        "https://fr.wikipedia.org:8443/",
        "https://fr.wikipedia.org\\@example.test/",
        "https://fr.wikipedia.org/\nx",
        "https://xfr.wikipedia.org/",
        "https://fr.wikipedıa.org/",
        "https://[::1",
        "https:///fr.wikipedia.org",
        "HTTP://fr.wikipedia.org/",
        "https://fr.wikipedia.org/" + "x" * 300,
    ],
)
def test_refused_links(link: str) -> None:
    assert link_problem(link, ["fr.wikipedia.org"])


def test_accepted_links() -> None:
    for link in ("https://fr.wikipedia.org/wiki/Mot", "https://m.fr.wikipedia.org/?a=1#b"):
        assert link_problem(link, ["fr.wikipedia.org"]) is None


def test_ordinary_french_is_accepted() -> None:
    texts = [
        "Il est 14 h 30. Le train part à 15.45, voie 7.",
        "En 2024, 1 250 000 personnes habitaient ici.",
        "Ça coûte 12.50 fr. Vraiment ?",
        "« L'ami d'Éric » : c'est où… ici !",
        "Complète\u00a0: Je ___ (être) content(e).",
        "3 < 5 et 7 > 2",
        "Conrad a zutilisé",
    ]
    assert wording_problems(texts, ["con", "zut"]) == []


def test_spam_in_comments_is_limited(item: Item, others: list[User]) -> None:
    for number in range(30):
        moderation.write_comment(item.pk, f"Message {number}", by=others[0])
    assert "Maximum 30" in refused(
        lambda: moderation.write_comment(item.pk, "Encore", by=others[0])
    )


def test_blocked_account_does_nothing(item: Item, others: list[User]) -> None:
    client = sign_in(others[0])
    User.objects.filter(pk=others[0].pk).update(is_active=False)
    assert client.get("/communaute/").status_code == 302
    refused(lambda: writing.publish(write("x"), author=others[0]))


def test_differences_word_by_word() -> None:
    pieces = compare_texts("Je suis allé au parc", "Je suis allée au grand parc")
    assert [(piece.kind, piece.text) for piece in pieces] == [
        ("same", "Je suis "),
        ("removed", "allé"),
        ("added", "allée"),
        ("same", " au "),
        ("added", "grand "),
        ("same", "parc"),
    ]


@pytest.mark.django_db(transaction=True)
def test_two_requests_at_once_do_not_pass_the_limit() -> None:
    create_references()
    user = member("Pressé", days=1)
    drafts = [write(f"En même temps {number}") for number in range(8)]

    def send(draft: Writing) -> bool:
        try:
            writing.publish(draft, author=user)
        except BusinessError:
            return False
        finally:
            connection.close()
        return True

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(send, drafts)) == 3


@pytest.mark.django_db(transaction=True)
def test_two_votes_at_once_apply_a_correction_once() -> None:
    create_references()
    author, proposer, *voters = [member(f"Personne {letter}") for letter in "ABCDE"]
    item = writing.publish(write(), author=author)
    proposal = writing.propose(item.pk, write("Mieux"), reason="Test", by=proposer)

    def vote(user: User) -> None:
        try:
            writing.vote(proposal.pk, by=user)
        except BusinessError:
            pass
        finally:
            connection.close()

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(vote, voters))
    assert item.versions.count() == 2
