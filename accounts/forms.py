from django import forms


class EmployeeCreateForm(forms.Form):
    """New employee details. The supervisor is always the signed-in user.

    Uniqueness and the role rules are checked by the onboarding service's
    model validation, which the view maps back onto these fields.
    """

    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    username = forms.CharField(
        max_length=150, help_text="Used to sign in. Letters, digits and @.+-_ only."
    )
    employee_id = forms.CharField(label="Employee ID", max_length=20)
    job_title = forms.CharField(max_length=100)
    department = forms.CharField(max_length=100, required=False)
    hire_date = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"})
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "input w-full")
