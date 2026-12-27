#include "pofo_screen.h"
#include "pofo_dialog.h"
#include "pofo_menu.h"
#include "tiny.h"
#include "pftc_proto.h"
#include "gui_core.h"
#include "gui.h"
#include "valid.h"
#include "gui_shared.h"

static char invalid_ipv4_dialog_text[] = "Invalid IPv4 address.";
static char invalid_prefix_dialog_text[] = "Prefix must be 0-32.";

/* Local copy makes ESC discard all edits from this screen. */
static struct ip_settings edit;

static char ip_settings_static_text[] = POFO_MENU_TITLE("IP settings")
    POFO_MENU_ITEM("Mode")
    POFO_MENU_ITEM("IP")
    POFO_MENU_ITEM("Prefix")
    POFO_MENU_ITEM("Gateway")
    POFO_MENU_ITEM("IPv6")
    POFO_MENU_ITEM("Done");
static char ip_settings_dhcp_text[] = POFO_MENU_TITLE("IP settings")
    POFO_MENU_ITEM("Mode")
    POFO_MENU_ITEM("IPv6")
    POFO_MENU_ITEM("Done");

/* Values for the items of ip_settings_static/dhcp_text (Done has none). */
static void build_ip_settings_values()
{
    char *p;

    if (edit.ip_mode == PFTC_IP_MODE_STATIC) {
        p = put_value(menu_values, "Static");
        p = put_value(p, edit.ip);
        p = put_value(p, edit.prefix);
        p = put_value(p, edit.gateway);
    } else {
        p = put_value(menu_values, "DHCP");
    }
    p = put_value(p, yesno(edit.ipv6_enabled));
    *p = 0;
}

static void edit_address(title, value)
char *title;
char *value;
{
    edit_field_validated(title, value, sizeof(edit.ip) - 1, 18,
                         is_valid_ipv4, invalid_ipv4_dialog_text);
}

enum nav_state do_ip_settings()
{
    int item;
    int last_item;
    int done_item;

    tiny_mem_copy(&edit, &interface_settings.ip, sizeof(edit));

    pofo_set_cursor_mode(POFO_CURSOR_BLOCK);
    last_item = 0;

    for (;;) {
        if (screen_push(SETTINGS_SCREEN_TOP_LEFT,
                        SETTINGS_SCREEN_BOTTOM_RIGHT) != 0) {
            show_out_of_memory_error();
            return NAV_INTERFACE_MENU;
        }

        build_ip_settings_values();
        done_item = edit.ip_mode == PFTC_IP_MODE_STATIC ? 5 : 2;

        item = menu_show(edit.ip_mode == PFTC_IP_MODE_STATIC
                             ? ip_settings_static_text : ip_settings_dhcp_text,
                         menu_values, last_item);

        if (item == -1 || item == done_item) {
            if (item == done_item)
                tiny_mem_copy(&interface_settings.ip, &edit, sizeof(edit));
            pofo_set_cursor_mode(POFO_CURSOR_OFF);
            screen_pop();
            return NAV_INTERFACE_MENU;
        }

        last_item = item;
        if (edit.ip_mode != PFTC_IP_MODE_STATIC) {
            switch (last_item) {
            case 0:
                edit.ip_mode = PFTC_IP_MODE_STATIC;
                break;
            case 1:
                edit.ipv6_enabled = !edit.ipv6_enabled;
                break;
            }
            screen_pop();
            continue;
        }

        switch (last_item) {
        case 0:
            edit.ip_mode = PFTC_IP_MODE_DHCP;
            break;
        case 1:
            edit_address("IP", edit.ip);
            break;
        case 2:
            /* Two digits: the validator only accepts 0-32 anyway. */
            edit_field_validated("Prefix", edit.prefix, 2, 12,
                                 is_valid_prefix, invalid_prefix_dialog_text);
            break;
        case 3:
            edit_address("Gateway", edit.gateway);
            break;
        case 4:
            edit.ipv6_enabled = !edit.ipv6_enabled;
            break;
        }
        screen_pop();
    }
}

enum nav_state do_info_screen()
{
    pofo_set_cursor_mode(POFO_CURSOR_OFF);
    pofo_error_dialog(DIALOG_TOP_LEFT, not_supported_dialog_text);
    return NAV_ROOT_MENU;
}
