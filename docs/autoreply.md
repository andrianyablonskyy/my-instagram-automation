# Auto-reply and the record of accounts

The server reads comments and Direct messages of @andrian.yablonskyy once a minute and:

- **records every account** that commented or wrote, on <https://inst.yablonskyy.com/contacts>
  (behind the dashboard login);
- **answers the keyword** ЧЕКЛІСТ: the checklist link goes to Direct, then a short public reply
  under the comment. The keyword also works when sent straight to Direct;
- **flags leads**: АУДИТ and ПЛАН are highlighted, with no automatic answer.

Sending is **off** until it is switched on at `/contacts`. Accounts are recorded either way.
When it is switched on, waiting comments from the last 6.5 days get their checklist too, except
those answered by hand.

| What | Where |
|---|---|
| Keyword, message and PDF | `config/checklists.yml`, `checklists/*.pdf` |
| Public replies, lead words | `config/autoreply.yml` |
| Code | `src/igauto/inbox.py` (Instagram), `src/igauto/contacts.py` (record) |
| Data | `contacts.db` in the `data` volume on the server, never in this repository |

## Connect Instagram (once)

It needs its own token, separate from the publishing one. The publishing token uses Facebook
Login, and with Standard Access that API
[only messages people with a role on the app](https://developers.facebook.com/documentation/business-messaging/instagram-messaging/features/send-message).
The Instagram Login API asks for
[Standard Access when the app serves accounts you own](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/messaging-api.md).

1. <https://developers.facebook.com/apps> → the app → add the Instagram product → *API setup with
   Instagram login*. Add the permissions `instagram_business_basic`,
   `instagram_business_manage_comments`, `instagram_business_manage_messages`.
2. *Generate access tokens* → add @andrian.yablonskyy → *Generate token*.
3. Save it as the GitHub **secret** `IG_MESSAGING_TOKEN` and run *Deploy to server*.
4. In the app settings set the privacy policy URL to <https://inst.yablonskyy.com/privacy> and
   publish the app (Live mode).
5. Check `/contacts` says that Instagram is connected, and switch the auto-reply on.
6. **Test from an account that has no role on the app**: comment ЧЕКЛІСТ under a post.

Step 6 matters: Meta's pages disagree on whether strangers can be reached without Advanced
Access. If the message is refused, `/contacts` shows Meta's error, and the app needs App Review
for the two `manage` permissions.

The server renews the token every 30 days by itself and keeps the new one in the `data` volume.
No app secret is needed.

## Limits

- One private message per comment, within 7 days; an answer in Direct within 24 hours.
- One person gets the same checklist at most once a day.
- A message is never sent twice: after a timeout it is marked "не надіслано" and left to you.
  Clear refusals are retried up to 10 times, less and less often.
- 1000 bytes per message, about 500 Cyrillic letters.
- The message may land in the person's *message requests* folder.

## Deleting someone's data

`/contacts` → the account → *Видалити дані акаунта*. Only a hash of the name and id stays, so
the old comments aren't recorded again.
