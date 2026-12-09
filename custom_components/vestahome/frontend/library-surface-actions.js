const actions=[
  ['refresh-library','refresh'],
  ['carousel-prev','previous'],
  ['carousel-next','next'],
  ['load','load'],
  ['reconcile','reconcile'],
  ['owned-acknowledge','acknowledge'],
  ['delete-selected','delete_selected'],
  ['restore-selected','restore_selected'],
  ['purge-selected','purge_selected'],
];

// Bind the shared shell once. The active records owner admits every action
// against its own current selection, authority and original outcome.
export function installLibrarySurfaceActions(surface,dispatch){
  for(const [selector,action] of actions)
    surface.querySelector('[data-'+selector+']').onclick=()=>dispatch(action);
}

export function captureLibrarySurfaceControls(surface){
  const controls=actions.map(([selector])=>{
    const control=surface.querySelector('[data-'+selector+']');
    return [control,control.hidden,control.disabled];
  });
  const outcome=surface.querySelector('.outcome'),hidden=outcome.hidden;
  return ()=>{
    for(const [control,wasHidden,wasDisabled] of controls){
      control.hidden=wasHidden;
      control.disabled=wasDisabled;
    }
    outcome.hidden=hidden;
  };
}
