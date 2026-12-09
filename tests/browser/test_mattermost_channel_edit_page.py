"""Read the product-shaped controls and post identities from an actual browser."""
import pytest
from playwright.sync_api import Error

from examples.mattermost_api.channel_edit_page import _OWN, _READ_EDIT, _ROW_ID, _SAVE
from refracto_browser._hover import PinnedHover
from tests.browser.test_mattermost_channel_mapping import (
    GROUP_ID, NEW_ID, OLD_ID, browser, card, page, snapshot,
)


def own(identity, message, *, editing=False):
    classes = 'post current--user' + (' post--editing' if editing else '')
    return card(identity, message).replace('class="post"', f'class="{classes}"')


def badge(identity):
    return (f'<button class="style--none"><span class="post-edited__indicator" '
            f'id="postEdited_{identity}" data-post-id="{identity}" data-edited-at="1">'
            '<svg width="8" height="8"></svg>Edited</span></button>')


def test_edited_badge_excludes_only_the_actual_control_and_its_separator(page):
    text = "A message ending with Edited"
    snapshot(page, own(NEW_ID, f"<p>{text} {badge(NEW_ID)}</p>"), card(OLD_ID, text),
             card(GROUP_ID, "Members joined", system=True))
    # React emits its indicator separator as a separate text node.
    page.locator(f"#post_{NEW_ID} p").evaluate(
        "p => p.firstChild.splitText(p.firstChild.length - 1)")
    actual = page.evaluate(_READ_EDIT)
    assert actual["channel.view"]["anonymous"][0]["fields"]["own_post_count"] == 1
    assert actual["channel.view"]["anonymous"][0]["fields"]["grouped_activity_count"] == 1
    assert actual["channel.posts"]["identified"] == [
        {"id": identity, "fields": {"post_id": identity, "message": text}}
        for identity in (NEW_ID, OLD_ID)]


@pytest.mark.parametrize("message", [
    f"<p>Keep {badge(NEW_ID)} after</p>",
    f"<p>Keep {badge(NEW_ID)}</p> outside",
    f"before <p>Keep {badge(NEW_ID)}</p>",
    f"<p>Keep {badge(OLD_ID)}</p>",
    f"<p>Keep{badge(NEW_ID)}</p>",
    f"<p>Keep {badge(NEW_ID).replace('</button>', 'more</button>')}</p>",
])
def test_unrecognized_edited_message_does_not_silently_lose_visible_text(page, message):
    snapshot(page, own(NEW_ID, message))
    assert page.evaluate(_READ_EDIT) is False


def trigger(identity):
    return (f'<div class="post-menu"><button class="post-menu__item" id="CENTER_button_{identity}" '
            f'data-testid="PostDotMenu-Button-{identity}" aria-expanded="true" '
            f'aria-controls="CENTER_dropdown_{identity}">More</button></div>')


def menu(identity):
    return (f'<div class="MuiPopover-root"><ul role="menu" id="CENTER_dropdown_{identity}">'
            f'<li role="menuitem" id="edit_post_{identity}" data-testid="edit_post_{identity}">'
            'Edit</li></ul></div>')


def test_edit_item_belongs_to_expanded_row_and_closing_portal_is_transient(page):
    snapshot(page, own(NEW_ID, "Draft"), card(OLD_ID, "Other"))
    page.locator(f"#post_{NEW_ID} .post__header").evaluate(
        "(header, html) => header.insertAdjacentHTML('beforeend', html)", trigger(NEW_ID))
    page.locator("body").evaluate("(body, html) => body.insertAdjacentHTML('beforeend', html)", menu(NEW_ID))
    actual = page.evaluate(_READ_EDIT)
    assert actual["channel.edit_menu_item"]["anonymous"] == [{"fields": {}}]
    assert actual["channel.post_tools"]["identified"] == [{"id": NEW_ID, "fields": {"post_id": NEW_ID}}]
    page.locator("[role=menuitem]").evaluate("(e, id) => e.id = 'edit_post_' + id", OLD_ID)
    assert page.evaluate(_READ_EDIT) is False
    page.locator("[role=menuitem]").evaluate("(e, id) => e.id = 'edit_post_' + id", NEW_ID)
    page.locator(".MuiPopover-root").evaluate("e => e.setAttribute('aria-hidden', 'true')")
    assert page.evaluate(_READ_EDIT) is False
    page.locator(".MuiPopover-root").evaluate("e => e.remove()")
    page.locator(f"#CENTER_button_{NEW_ID}").evaluate("e => e.setAttribute('aria-expanded', 'false')")
    actual = page.evaluate(_READ_EDIT)
    assert actual["channel.post_editor"]["identified"] == []
    assert actual["channel.edit_menu_item"]["anonymous"] == []


def test_editor_identity_is_read_from_row_and_value_from_the_live_textarea(page):
    snapshot(page, own(NEW_ID, "Before", editing=True), card(OLD_ID, "After"))
    editor = ('<div class="post-edit__container" data-testid="post-edit-container"><form>'
              '<textarea data-testid="edit_textbox" id="edit_textbox">Before</textarea>'
              '<div class="post-body__footer"><button class="save">Save</button></div></form></div>')
    body = page.locator(f"#post_{NEW_ID} [data-testid=post-body]")
    body.evaluate("(node, html) => node.innerHTML = html", editor)
    page.locator("#edit_textbox").fill("After")
    actual = page.evaluate(_READ_EDIT)
    assert actual["channel.post_editor"]["identified"] == [{"id": NEW_ID, "fields": {"value": "After"}}]
    assert actual["channel.posts"]["identified"][0] == {"id": NEW_ID, "fields": {"post_id": NEW_ID}}
    row = page.locator(_OWN)
    assert row.evaluate(_ROW_ID) == NEW_ID
    assert row.locator(_SAVE).count() == 1
    body.evaluate("(e, id) => e.id = id + '_message'", OLD_ID)
    assert row.evaluate(_ROW_ID) is None
    assert page.evaluate(_READ_EDIT) is False


def test_hover_multiple_own_posts_rejected_without_choosing_by_text_or_order(page):
    snapshot(page, own(NEW_ID, "Same"), own(OLD_ID, "Same"))
    with pytest.raises(Error, match="hover target unavailable"):
        PinnedHover(page, _OWN, "hover", lambda: 1000)

def test_expanded_menu_waits_for_mount_and_paint_without_waiting_for_edit_item(page):
    snapshot(page, own(NEW_ID, "Draft"))
    page.locator(".post__header").evaluate(
        "(e, html) => e.insertAdjacentHTML('beforeend', html)", trigger(NEW_ID))
    assert page.evaluate(_READ_EDIT) is False
    # Open a real CSS transition around a stable menu with no Edit permission.
    page.locator("body").evaluate("""(body, id) => {
        const paper = document.createElement('div');
        paper.className = 'MuiPopover-paper';
        paper.style.cssText = 'opacity:0;transition:opacity 30s linear';
        paper.innerHTML = '<ul role="menu"><li role="menuitem">Copy link</li></ul>';
        paper.firstChild.id = 'CENTER_dropdown_' + id;
        body.append(paper);
        getComputedStyle(paper).opacity;
        paper.style.opacity = '1';
        getComputedStyle(paper).opacity;
    }""", NEW_ID)
    assert page.locator(".MuiPopover-paper").evaluate("e => e.getAnimations().length") == 1
    assert page.evaluate(_READ_EDIT) is False
    page.locator(".MuiPopover-paper").evaluate("e => e.getAnimations()[0].finish()")
    result = page.evaluate(_READ_EDIT)
    assert result["channel.edit_menu_item"]["anonymous"] == []
