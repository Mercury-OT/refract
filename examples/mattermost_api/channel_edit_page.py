"""Desktop page controls for editing one's sole visible ordinary channel post."""
from functools import partial

from refracto_browser import ObjectTarget

from .channel_page import ChannelPageUi, _READ_TIMELINE, read_rendered


_CARDS = ('#post-list[role="main"] #postListContent #postListScrollContainer '
          '> .innerList > .item_measurer > div > div.post[data-testid="postView"]')
_OWN = _CARDS + '.current--user:not(.post--system)'
_CONTENT = ':scope > .post__content[data-testid="postContent"] > div > '
_BODY = _CONTENT + '.post__body[data-testid="post-body"]'
_MORE = _CONTENT + '.post__header .post-menu button.post-menu__item[id^="CENTER_button_"]'
_EDITOR = _BODY + ' div.post-edit__container[data-testid="post-edit-container"]'
_TEXTBOX = 'textarea#edit_textbox[data-testid="edit_textbox"]'
_SAVE = _EDITOR + ' .post-body__footer > button.save'
_MENU = '[role="menu"][id^="CENTER_dropdown_"]'
_EDIT_ITEM = _MENU + ' > [role="menuitem"][id^="edit_post_"][data-testid^="edit_post_"]'

# Both the outer row and its nested product-owned body carry the post ID.
# Do not interpolate an expected ID into a selector or a JavaScript fragment.
_ROW_ID = r"""row => {
    const id = /^post_([a-z0-9]{26})$/.exec(row.id)?.[1];
    const bodies = row.querySelectorAll(BODY_SELECTOR);
    if (!id || bodies.length !== 1 || bodies[0].id !== id + '_message') return null;
    const triggers = row.querySelectorAll(MORE_SELECTOR);
    if (triggers.length > 1 || (triggers.length &&
            (triggers[0].id !== 'CENTER_button_' + id ||
             triggers[0].dataset.testid !== 'PostDotMenu-Button-' + id))) return null;
    return id;
}""".replace('BODY_SELECTOR', repr(_BODY)).replace('MORE_SELECTOR', repr(_MORE))

_EDIT_OBSERVER = r"""visible => {
    const tools = {identified: [], anonymous: []};
    const editors = {identified: [], anonymous: []};
    const menuItems = {identified: [], anonymous: []};
    let own = 0;
    const menuOwners = new Map();
    const rowId = ROW_READER;

    function observe(card, id) {
        if (!card.matches('.current--user:not(.post--system)')) {
            return !card.classList.contains('post--editing');
        }
        own++;
        if (!id || rowId(card) !== id) return false;
        const buttons = [...card.querySelectorAll(MORE_SELECTOR)].filter(visible);
        if (buttons.length) {
            const trigger = buttons[0];
            if (trigger.getAttribute('aria-controls') !== 'CENTER_dropdown_' + id) return false;
            menuOwners.set(id, trigger);
            tools.identified.push({id, fields: {post_id: id}});
        }
        if (card.classList.contains('post--editing')) {
            const containers = [...card.querySelectorAll(EDITOR_SELECTOR)].filter(visible);
            if (containers.length !== 1) return false;
            const boxes = [...containers[0].querySelectorAll(TEXTBOX_SELECTOR)].filter(visible);
            if (boxes.length !== 1) return false;
            editors.identified.push({id, fields: {value: boxes[0].value}});
        }
        return true;
    }

    function message(body, id) {
        const badges = body.querySelectorAll('.post-edited__indicator');
        if (!badges.length) return body.innerText;
        if (badges.length !== 1) return null;
        const badge = badges[0];
        if (!id || badge.id !== 'postEdited_' + id || badge.dataset.postId !== id ||
                !/^[1-9][0-9]*$/.test(badge.dataset.editedAt) || !visible(badge)) return null;
        // This pilot edits a single plain-text paragraph. A different DOM
        // shape is unsupported rather than being truncated to its first text.
        const paragraph = body.firstChild;
        if (body.childNodes.length !== 1 || paragraph.nodeName !== 'P' ||
                paragraph.childNodes.length < 2) return null;
        // React can render the message and the separator as adjacent text
        // nodes even though serializing them to HTML joins the two.
        const control = paragraph.lastChild;
        const textNodes = [...paragraph.childNodes].slice(0, -1);
        if (textNodes.some(node => node.nodeType !== Node.TEXT_NODE) ||
                !textNodes.at(-1).data.endsWith(' ')) return null;
        if (control !== badge && !(control instanceof HTMLButtonElement &&
            control.matches('.style--none') && control.childNodes.length === 1 &&
            control.firstChild === badge)) return null;
        // Mattermost adds one literal space immediately before its indicator.
        // Keep any whitespace in the actual message as rendered by Chromium.
        return paragraph.innerText.endsWith(' ' + control.innerText)
            ? paragraph.innerText.slice(0, -control.innerText.length - 1) : null;
    }

    function finish(result) {
        for (const trigger of menuOwners.values()) {
            if (trigger.getAttribute('aria-expanded') !== 'true') continue;
            // The expanded trigger can paint before the controlled portal has
            // mounted or before its opening transition has made it visible.
            const menu = document.getElementById(trigger.getAttribute('aria-controls'));
            if (!menu?.matches(MENU_SELECTOR) || !visible(menu)) return false;
            const paper = menu.closest('.MuiPopover-paper');
            if (paper?.getAnimations().some(a => a.pending || a.playState === 'running')) {
                return false;
            }
        }
        for (const menu of document.querySelectorAll(MENU_SELECTOR)) {
            // The product closes the portal before running its edit callback.
            // A still-mounted, aria-hidden portal is a transition, even while
            // its exit animation continues to paint the menu for a few frames.
            if (menu.closest('.MuiPopover-root[aria-hidden="true"]')) return false;
        }
        for (const item of document.querySelectorAll(EDIT_ITEM_SELECTOR)) {
            if (!visible(item)) continue;
            const id = item.id.slice('edit_post_'.length);
            const trigger = menuOwners.get(id);
            if (item.dataset.testid !== item.id || !trigger ||
                    item.parentElement.id !== trigger.getAttribute('aria-controls') ||
                    trigger.getAttribute('aria-expanded') !== 'true') return false;
            menuItems.anonymous.push({fields: {}});
        }
        result['channel.view'].anonymous[0].fields.own_post_count = own;
        result['channel.post_tools'] = tools;
        result['channel.post_editor'] = editors;
        result['channel.edit_menu_item'] = menuItems;
        return true;
    }
    return {observe, message, finish};
}""".replace('ROW_READER', _ROW_ID).replace('MORE_SELECTOR', repr(_MORE)).replace(
    'EDITOR_SELECTOR', repr(_EDITOR)).replace('TEXTBOX_SELECTOR', repr(_TEXTBOX)).replace(
    'EDIT_ITEM_SELECTOR', repr(_EDIT_ITEM)).replace('MENU_SELECTOR', repr(_MENU))
_READ_EDIT = f"() => ({_READ_TIMELINE})({_EDIT_OBSERVER})"


class ChannelEditUi(ChannelPageUi):
    logical_user = 'member'
    snapshot = staticmethod(partial(read_rendered, script=_READ_EDIT))

    def supports_object_targeting(self, mode):
        return mode == 'live'

    def supports_hover(self, mode):
        return mode == 'live'

    def perform_control(self, context, permit):
        scoped = {
            ('click', 'channel.post_more'): ObjectTarget(_OWN, _MORE, _ROW_ID),
            ('click', 'channel.save_edit'): ObjectTarget(_OWN, _SAVE, _ROW_ID),
        }
        control = (permit.action, permit.target)
        if control in scoped:
            return self.browser.perform(context, permit, object_target=scoped[control])
        selectors = {
            ('hover', 'channel.own_post'): _OWN,
            ('click', 'channel.edit_menu_item'): _EDIT_ITEM,
            ('fill', 'channel.edit_textbox'): _OWN + '.post--editing [data-testid="post-edit-container"] ' + _TEXTBOX,
        }
        if control in selectors:
            return self.browser.perform(context, permit, selector=selectors[control])
        return super().perform_control(context, permit)
