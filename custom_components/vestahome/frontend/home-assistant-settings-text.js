export const HA_SETTINGS_TEXT=Object.freeze({scripts:'Scripts',automation:'Automation',activities:'Activities',activityHelp:'Choose which future events appear in Home Assistant Activity.',scope:'Vestaboard',all:'All Vestaboards and Playgrounds',name:'Activity name',description:'Description',defaults:'restore defaults',save:'save',refresh:'refresh',openAutomations:'open automations',events:'Available events',how:'How to use an event',automations:'Automations using VestaHome',discoveryHelp:'Direct event references are detected. Templates, blueprints and indirect script calls may need manual review.',noAutomations:'No direct VestaHome event triggers found.',incomplete:'Some automations could not be checked. The list may be incomplete.',error:'Settings could not be confirmed. Refresh before saving again.',discoveryError:'Automation discovery could not be completed. Refresh to try again.',enabled:'Enabled',disabled:'Disabled',unknown:'Unavailable',future:'Future Activity only; automation events and existing history are unchanged.'});
export const CALENDAR_SETTINGS_TEXT=Object.freeze({
  tab:'Calendars',
  intro:'Each Vestaboard and Playground has a read-only Publication schedule calendar in Home Assistant.',
  visibility:'Select a board’s calendar in Home Assistant to see its upcoming publications, including repeating schedules. Private publications appear as busy time slots titled “Private scheduled publication,” with the content hidden. Public and private events show “Scheduled by” when the scheduler’s display name is known.',
  manage:'Create, edit, and cancel scheduled publications in VestaHome.',
  open:'open calendars',
});
export const TRIGGER_COPY_TEXT=Object.freeze({label:'Copy trigger example',copied:'Copied',manual:'Press Ctrl+C / Command+C to copy the selected example.'});
export const ACTIVITY_TOOLTIP_TEXT=Object.freeze({scope:'Choose which boards’ Activity recording settings to edit. Switching boards keeps unsaved edits.',all:'Changes apply to all currently configured Vestaboards and Playgrounds. Switching boards keeps unsaved edits.',mixed:'This activity is enabled on some boards and disabled on others. Changing it applies your choice to all selected boards.',choice:'Record this activity for the selected boards. Changes affect future Activity only.',save:'Save Activity recording preferences for the selected boards. Unsaved edits for other boards are kept.',defaults:'Restore the default choices for the selected boards. Save to apply them.',refresh:'Reload verified preferences and discard unsaved Activity edits.'});
export const ACTIVITY_ROWS=Object.freeze([
  ['publication','Publication accepted','A manual or scheduled board publication was acknowledged.'],
  ['observation','Board change detected','A verified change was observed, excluding our own publication readback.'],
  ['blocked','Publication blocked','Current scheduling or admission policy prevented publication.'],
  ['delivery_problem','Publication failed or uncertain','Record confirmed rejection or uncertain delivery with distinct wording.'],
  ['script_requested','Script request accepted','HA accepted the attached script request; HA owns execution and its trace.'],
  ['script_problem','Script request failed or uncertain','The script could not be requested reliably; board publication is unchanged.'],
  ['rotation','Rotation started, stopped or interrupted','A rotation started or ended, including completion and interruption.'],
  ['rotation_member','Rotation member published','Each accepted rotation member publication. Off by default to reduce repetition.'],
  ['schedule','Schedule missed or skipped','A scheduled publication was missed or skipped, with its verified reason.'],
  ['connection','Connection lost or restored','A confirmed transition, filtering a single transient failed read.']
]);
export const AUTOMATION_EVENTS=Object.freeze([
  ['vestahome_published','Publication accepted by the board or durably saved to Playground; physical animation may still be running.'],
  ['vestahome_publish_blocked','A valid, authorized publication was refused by current scheduling or admission policy.'],
  ['vestahome_publish_failed','The board definitively rejected a dispatched publication. Unknown delivery does not emit this event.']
]);
