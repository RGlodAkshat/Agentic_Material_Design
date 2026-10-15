// This module changes presentation only. Existing form controls stay mounted,
// retaining their values, event handlers, IDs and browser input state.
export const WIZARD_STEPS = Object.freeze([
  {id:'case', title:'Case & loading', description:'Name the experiment, choose a starting case and set the loading procedure and axis.'},
  {id:'geometry', title:'Lattice geometry', description:'Define the periodic surface, specimen dimensions, cell counts, wall and sampling resolution.'},
  {id:'material', title:'Material', description:'Choose a reference material or enter the isotropic properties and hardening data for your specimen.'},
  {id:'conditions', title:'Test conditions', description:'Specify the active impact or compression experiment in physical units.'},
  {id:'contact', title:'Contact & integration', description:'Review contact, numerical integration and requested history and animation output.'},
  {id:'review', title:'Review & run', description:'Review the complete experiment, validate its resolved settings, then prepare a mesh or run the simulation.'},
]);

const make = (tag, className, text) => {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text != null) element.textContent = text;
  return element;
};

export class SetupWizard {
  constructor(form, options={}) {
    if (!(form instanceof HTMLFormElement)) throw new TypeError('SetupWizard expects the existing case form.');
    this.form = form;
    this.options = options;
    this.groups = [...form.children].filter(element => element.matches('.input-group'));
    if (this.groups.length !== 5) throw new Error('SetupWizard requires five direct .input-group form sections.');
    this.steps = WIZARD_STEPS;
    this.reviewElement = options.reviewElement || null;
    this.index = 0;
    this.completed = new Set();
    this._original = this.groups.map(group => ({hidden:group.hidden, classHidden:group.classList.contains('hidden'), open:group.open}));
    this._reviewHidden = this.reviewElement?.hidden;
    this._reviewClassHidden = this.reviewElement?.classList.contains('hidden');
    this._controller = new AbortController();
    this._signal = this._controller.signal;
    this.navigation = options.navigationElement || make('div', 'wizard-navigation');
    this._ownsNavigation = !options.navigationElement;
    if (this._ownsNavigation) form.before(this.navigation);
    this.navigation.classList.add('wizard-navigation');
    this._buildNavigation();
    this._onInput = event => {
      event.target.removeAttribute('aria-invalid');
      if (event.target.dataset.wizardCustomError === 'true') {
        event.target.setCustomValidity('');
        delete event.target.dataset.wizardCustomError;
      }
      const changed = this.groups.findIndex(group => group.contains(event.target));
      for (const step of [...this.completed]) if (step >= changed) this.completed.delete(step);
      this._showError('');
      this._renderNavigation();
    };
    form.addEventListener('input', this._onInput, {signal:this._signal});
    form.addEventListener('change', this._onInput, {signal:this._signal});
    for (const group of this.groups) {
      group.open = true;
      const summary = [...group.children].find(element => element.tagName === 'SUMMARY');
      // The wizard controls section visibility. Keep its title from collapsing
      // the only active section; nested advanced details remain interactive.
      summary?.addEventListener('click', event => event.preventDefault(), {signal:this._signal});
      group.addEventListener('toggle', () => { if (!group.open) group.open = true; }, {signal:this._signal});
    }
    this.refresh({focus:false});
  }

  _buildNavigation() {
    this.heading = make('div', 'wizard-heading');
    this.kicker = make('p', 'wizard-kicker');
    this.title = make('h3', 'wizard-step-title');
    this.title.tabIndex = -1;
    this.description = make('p', 'wizard-step-description');
    this.heading.append(this.kicker, this.title, this.description);
    this.progress = make('progress', 'wizard-progress');
    this.progress.max = this.steps.length;
    this.progress.setAttribute('aria-label', 'Input setup step');
    this.list = make('ol', 'wizard-step-list');
    this.list.setAttribute('aria-label', 'Experiment setup steps');
    this.stepButtons = this.steps.map((step, index) => {
      const item = make('li'), button = make('button', 'wizard-step-button');
      button.type = 'button';
      button.dataset.step = String(index);
      const number = make('span', 'wizard-step-number', String(index+1));
      number.setAttribute('aria-hidden', 'true');
      const label = make('span', 'wizard-step-label', step.title);
      button.append(number, label);
      button.addEventListener('click', () => this.goTo(index), {signal:this._signal});
      item.append(button);
      this.list.append(item);
      return button;
    });
    this.error = make('p', 'wizard-step-error');
    this.error.hidden = true;
    this.error.setAttribute('role', 'alert');
    this.navigation.replaceChildren(this.heading, this.progress, this.list, this.error);
    this.controls = this.options.controlsElement || make('div', 'wizard-controls');
    this._ownsControls = !this.options.controlsElement;
    this.controls.classList.add('wizard-controls');
    this.backButton = make('button', 'secondary wizard-back', '← Back');
    this.nextButton = make('button', 'primary wizard-next', 'Next →');
    this.backButton.type = this.nextButton.type = 'button';
    this.backButton.addEventListener('click', () => this.back(), {signal:this._signal});
    this.nextButton.addEventListener('click', () => this.next(), {signal:this._signal});
    this.stepStatus = make('p', 'wizard-position');
    this.stepStatus.setAttribute('aria-live', 'polite');
    this.stepStatus.setAttribute('role', 'status');
    this.controls.replaceChildren(this.backButton, this.stepStatus, this.nextButton);
    if (this._ownsControls) (this.reviewElement || this.form).after(this.controls);
  }

  _renderNavigation() {
    const step = this.steps[this.index];
    this.kicker.textContent = `STEP ${this.index+1} OF ${this.steps.length}`;
    this.title.textContent = step.title;
    this.description.textContent = step.description;
    this.progress.value = this.index+1;
    this.progress.setAttribute('aria-valuetext', `Step ${this.index+1} of ${this.steps.length}: ${step.title}`);
    this.stepStatus.textContent = `Step ${this.index+1} of ${this.steps.length}`;
    this.stepButtons.forEach((button, index) => {
      if (index === this.index) button.setAttribute('aria-current', 'step');
      else button.removeAttribute('aria-current');
      button.classList.toggle('is-complete', this.completed.has(index));
      button.setAttribute('aria-label', `Step ${index+1}: ${this.steps[index].title}${index === this.index ? ', current step' : this.completed.has(index) ? ', checked' : ''}`);
    });
    this.backButton.disabled = this.index === 0;
    this.nextButton.hidden = this.index === this.steps.length-1;
    this.nextButton.textContent = this.index === this.steps.length-2 ? 'Review inputs →' : 'Next →';
  }

  _showError(message, error=null) {
    this.error.textContent = message;
    this.error.hidden = !message;
    if (message) this.options.onError?.(error || new Error(message), this.index);
  }

  _isActive(field, group) {
    if (field.disabled || !field.willValidate || field.type === 'hidden') return false;
    // A closed <details> does not make a setting inactive: its values still
    // apply. Inspect explicit conditional visibility rather than layout boxes.
    for (let node = field; node && node !== group; node = node.parentElement) {
      if (node.hidden || node.classList.contains('hidden') || node.getAttribute('aria-hidden') === 'true') return false;
      const style = getComputedStyle(node);
      if (style.display === 'none' || style.visibility === 'hidden' || style.visibility === 'collapse') return false;
    }
    return true;
  }

  _revealField(field) {
    for (let node = field.parentElement; node && node !== this.form; node = node.parentElement) {
      if (node.tagName === 'DETAILS') node.open = true;
    }
    field.setAttribute('aria-invalid', 'true');
    field.focus({preventScroll:true});
    field.scrollIntoView({block:'center', behavior:'auto'});
    field.reportValidity();
  }

  _validate(index) {
    if (index >= this.groups.length) return true;
    const group = this.groups[index];
    const fields = [...group.querySelectorAll('input,select,textarea')].filter(field => this._isActive(field, group));
    for (const field of fields) {
      if (field.type === 'number' && field.value.trim() && !Number.isFinite(field.valueAsNumber)) {
        field.setCustomValidity('Enter a finite number.');
        field.dataset.wizardCustomError = 'true';
      }
      if (!field.checkValidity()) {
        this.index = index;
        this.refresh({focus:false,notify:true});
        const label = field.labels?.[0]?.textContent?.trim() || field.getAttribute('aria-label') || field.name || 'This field';
        this._showError(`${label}: ${field.validationMessage}`);
        this._revealField(field);
        return false;
      }
      field.removeAttribute('aria-invalid');
    }
    try {
      const valid = this.options.validateStep?.(index, group);
      if (valid === false || typeof valid === 'string') throw new Error(typeof valid === 'string' ? valid : 'Review this step before continuing.');
      if (valid?.then) throw new Error('SetupWizard validateStep must return synchronously.');
    } catch (error) {
      this.index = index;
      this.refresh({focus:false,notify:true});
      this._showError(error.message || 'Review this step before continuing.', error);
      return false;
    }
    this.completed.add(index);
    this._renderNavigation();
    return true;
  }

  validateCurrent() {
    this._showError('');
    return this._validate(this.index);
  }

  next() {
    if (this.index >= this.steps.length-1) return true;
    return this.goTo(this.index+1);
  }

  back() {
    return this.goTo(Math.max(0,this.index-1), {validate:false});
  }

  goTo(index, {validate=true,focus=true}={}) {
    const next = Number(index);
    if (!Number.isInteger(next) || next < 0 || next >= this.steps.length) throw new RangeError('SetupWizard step must be an integer from 0 to 5.');
    this._showError('');
    if (validate && next > this.index) {
      // Recheck earlier settings as a preset or external update can change
      // values without visiting each step again.
      for (let i=0; i<next; i++) if (!this._validate(i)) return false;
    }
    if (next === this.steps.length-1) {
      try {
        const result = this.options.onReview?.();
        if (result === false) return false;
        if (result?.then) throw new Error('SetupWizard onReview must return synchronously.');
      } catch (error) {
        this._showError(error.message || 'Review the inputs before continuing.',error);
        return false;
      }
    }
    this.index = next;
    this.refresh({focus,notify:true});
    return true;
  }

  refresh({focus=false,notify=true}={}) {
    this.groups.forEach((group,index) => {
      const active = index === this.index;
      group.hidden = !active;
      group.classList.toggle('hidden', !active);
      group.open = true;
    });
    if (this.reviewElement) {
      const active = this.index === this.steps.length-1;
      this.reviewElement.hidden = !active;
      this.reviewElement.classList.toggle('hidden', !active);
    }
    this._renderNavigation();
    if (notify) this.options.onStepChange?.(this.index, {...this.steps[this.index], isReview:this.index === this.steps.length-1, total:this.steps.length});
    if (focus) {
      this.title.focus({preventScroll:true});
      this.navigation.scrollIntoView({block:'start',behavior:'auto'});
    }
    return this;
  }

  // Reset navigation state only. The parent owns input defaults and cancellation.
  reset({focus=false}={}) {
    this.completed.clear();
    this.index = 0;
    this._showError('');
    for (const field of this.form.querySelectorAll('[aria-invalid]')) field.removeAttribute('aria-invalid');
    for (const field of this.form.querySelectorAll('[data-wizard-custom-error]')) {
      field.setCustomValidity('');
      delete field.dataset.wizardCustomError;
    }
    return this.refresh({focus,notify:true});
  }

  destroy() {
    this._controller.abort();
    this.groups.forEach((group,index) => {
      const original = this._original[index];
      group.hidden = original.hidden;
      group.classList.toggle('hidden', original.classHidden);
      group.open = original.open;
    });
    if (this.reviewElement) {
      this.reviewElement.hidden = this._reviewHidden;
      this.reviewElement.classList.toggle('hidden', this._reviewClassHidden);
    }
    if (this._ownsNavigation) this.navigation.remove();
    else this.navigation.replaceChildren();
    if (this._ownsControls) this.controls.remove();
    else this.controls.replaceChildren();
  }
}
