#ifndef PFTC_GUI_CORE_H
#define PFTC_GUI_CORE_H

#define STATUS_TOP_LEFT     POFO_COORD(7, 0)
#define STATUS_BOTTOM_RIGHT POFO_COORD(7, 39)

#define DIALOG_TOP_LEFT POFO_COORD(2, 2)

/* Every menu in the app shares one position and box style: rows 1-7,
   intentionally covering the status line too; screen_push/pop restores
   it once the menu closes. */
#define MENU_TOP_LEFT POFO_COORD(1, 2)
#define MENU_HEIGHT_LIMIT 7

/* Shared title/items build buffer for whichever menu is being shown -
   every screen rebuilds its text right before showing it, so nothing
   survives in here across screens. Sized for the largest, the WiFi
   scan list: "Scan results" + 10 entries of up to 32 SSID bytes plus
   " (WPA/WPA2, -128)", each zero-terminated, plus the final zero. */
#define MENU_TEXT_SIZE 528
extern char menu_text[MENU_TEXT_SIZE];
/* Settings menus' values text (one value per item, drawn right of it by
   the ROM): longest is Network settings, "Yes" + " " (Scan) + SSID (32)
   + PSK (64), each zero-terminated, plus the final zero. */
#define MENU_VALUES_SIZE 112
extern char menu_values[MENU_VALUES_SIZE];
/* Appends value as one values-text entry and returns the position past
   its terminator. An empty value would end the list early, so it is
   stored as " ". A value longer than menu_value_max is cut to that
   width, its last char replaced by '~'. */
char *put_value();
/* Value width limit for put_value(); MENU_VALUE_UNLIMITED unless a
   menu sets it to keep its box on screen (see fit_menu_values()). */
#define MENU_VALUE_UNLIMITED 0xFF
extern unsigned char menu_value_max;
/* The ROM does not clip a menu box: in 40x8 mode one wider than the
   screen wraps and garbles it. Calls build() to fill menu_values, and
   if text + values would end past the last screen column (logical
   width from pofo_screen_size(), 40 or 80), calls it again with
   menu_value_max lowered by the overflow. */
void fit_menu_values();

void status_init();
void status_set();
void status_offline();
void show_protocol_error();
void show_out_of_memory_error();
void show_applied_message();

/* Titleless progress dialog around a blocking request() - open with
   the action's text, close right after. */
void progress_dialog_open();
void progress_dialog_close();

/* Menu/dialog save/restore stack - push before, pop after. Returns 0,
   or POFO_NO_MEMORY if the stack is full or the area is larger than a
   frame (fall back to pofo_error_dialog then, never draw without
   something to restore). */
int screen_push();
void screen_pop();

/* pofo_menu_show() of text (and values, 0 = none) at MENU_TOP_LEFT with
   the given item preselected. Returns the picked item index, or -1 on
   ESC. */
int menu_show();
/* Complete one-shot menu: saves the screen under it, shows a block
   cursor, runs menu_show() with item 0 preselected, hides the cursor
   and restores the screen. Returns the item index, or -1 on ESC (also
   -1, after an "Out of memory" dialog, if the screen could not be
   saved - the caller goes back the same way it would on ESC). */
int menu_run();

/* One request/response exchange behind a progress dialog, with the
   common checks: transport failure, a response shorter than min_length
   (at least 2) and a status/error header that is not ok all show their
   error dialog and return 0. Otherwise returns the number of bytes now
   in response[]. */
unsigned int request();

#endif
