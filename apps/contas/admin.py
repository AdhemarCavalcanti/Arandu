from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, Q
from django.utils.translation import gettext_lazy as _

from .models import PerfilUsuario, Turma
from .services import atualizar_usuario, criar_usuario
from .validators import validar_matricula

User = get_user_model()

admin.site.site_header = 'Arandu · Saber Digital — Administração'
admin.site.site_title = 'Arandu Admin'
admin.site.index_title = 'Painel Técnico e Provisionamento de Equipe'


class PerfilUsuarioTurmaInline(admin.TabularInline):
    """Lista os estudantes vinculados diretamente na página da Turma."""

    model = PerfilUsuario
    extra = 0
    fields = ('nome', 'matricula', 'email', 'ativo')
    readonly_fields = ('nome', 'matricula', 'email')
    show_change_link = True
    can_delete = False


@admin.register(Turma)
class TurmaAdmin(admin.ModelAdmin):
    list_display = ('nome', 'turno', 'ano_letivo', 'total_alunos', 'ativa', 'criado_em')
    list_filter = ('turno', 'ano_letivo', 'ativa')
    search_fields = ('nome',)
    ordering = ('-ano_letivo', 'nome')
    readonly_fields = ('id', 'criado_em', 'atualizado_em')
    fieldsets = (
        (
            'Identificação da Turma',
            {
                'fields': ('nome', 'turno', 'ano_letivo', 'ativa'),
            },
        ),
        (
            'Auditoria',
            {
                'classes': ('collapse',),
                'fields': ('id', 'criado_em', 'atualizado_em'),
            },
        ),
    )
    inlines = [PerfilUsuarioTurmaInline]
    actions = ('ativar_turmas', 'desativar_turmas')

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(_total_alunos=Count('alunos', filter=Q(alunos__tipo=PerfilUsuario.TIPO_ALUNO)))
        )

    @admin.display(description='Total de Alunos', ordering='_total_alunos')
    def total_alunos(self, obj):
        return getattr(obj, '_total_alunos', 0)

    @admin.action(description='Ativar turmas selecionadas')
    def ativar_turmas(self, request, queryset):
        atualizadas = queryset.update(ativa=True)
        self.message_user(
            request,
            f'{atualizadas} turma(s) ativada(s) com sucesso.',
            level=messages.SUCCESS,
        )

    @admin.action(description='Desativar turmas selecionadas')
    def desativar_turmas(self, request, queryset):
        atualizadas = queryset.update(ativa=False)
        self.message_user(
            request,
            f'{atualizadas} turma(s) desativada(s) com sucesso.',
            level=messages.SUCCESS,
        )


class PerfilUsuarioCreationForm(forms.ModelForm):
    """Formulário unificado de provisionamento de Bibliotecário/Professor (ou Aluno) no Admin."""

    senha_inicial = forms.CharField(
        label='Senha inicial (opcional)',
        required=False,
        widget=forms.PasswordInput(render_value=False),
        help_text=(
            'Deixe em branco para gerar uma senha temporária segura automaticamente '
            '(exibida uma única vez na mensagem acima e enviada por e-mail).'
        ),
    )

    class Meta:
        model = PerfilUsuario
        fields = (
            'tipo',
            'nome',
            'email',
            'matricula',
            'turma',
            'telefone',
            'ativo',
            'precisa_trocar_senha',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields['tipo'].initial = PerfilUsuario.TIPO_BIBLIOTECARIO
            self.fields['precisa_trocar_senha'].initial = True

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if email and (
            PerfilUsuario.objects.filter(email__iexact=email).exists()
            or User.objects.filter(email__iexact=email).exists()
        ):
            raise forms.ValidationError(_('Já existe uma conta cadastrada com este e-mail.'))
        return email

    def clean_matricula(self):
        matricula = (self.cleaned_data.get('matricula') or '').strip()
        if not matricula:
            raise forms.ValidationError(_('A matrícula é obrigatória.'))
        validar_matricula(matricula)
        if PerfilUsuario.objects.filter(matricula__iexact=matricula).exists():
            raise forms.ValidationError(_('Já existe um usuário cadastrado com esta matrícula.'))
        return matricula

    def clean(self):
        cleaned_data = super().clean()
        senha = cleaned_data.get('senha_inicial') or ''
        if senha:
            nome = (cleaned_data.get('nome') or '').strip()
            partes = nome.split()
            email = cleaned_data.get('email') or ''
            matricula = cleaned_data.get('matricula') or ''
            usuario_previo = User(
                username=email or matricula or 'usuario',
                email=email,
                first_name=partes[0][:150] if partes else '',
                last_name=' '.join(partes[1:])[:150] if len(partes) > 1 else '',
            )
            try:
                validate_password(senha, user=usuario_previo)
            except DjangoValidationError as exc:
                self.add_error('senha_inicial', list(exc.messages))
        return cleaned_data


class PerfilUsuarioChangeForm(forms.ModelForm):
    """Formulário de edição sincronizada de PerfilUsuario + User no Django Admin."""

    nova_senha = forms.CharField(
        label='Redefinir senha (opcional)',
        required=False,
        widget=forms.PasswordInput(render_value=False),
        help_text='Preencha apenas se desejar alterar a senha de acesso deste usuário.',
    )

    class Meta:
        model = PerfilUsuario
        fields = (
            'tipo',
            'nome',
            'email',
            'matricula',
            'turma',
            'telefone',
            'ativo',
            'precisa_trocar_senha',
        )

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if email:
            perfil_em_uso = (
                PerfilUsuario.objects.filter(email__iexact=email)
                .exclude(pk=self.instance.pk)
                .exists()
            )
            qs_user = User.objects.filter(email__iexact=email)
            if self.instance.user_id:
                qs_user = qs_user.exclude(pk=self.instance.user_id)
            if perfil_em_uso or qs_user.exists():
                raise forms.ValidationError(_('Já existe uma conta cadastrada com este e-mail.'))
        return email

    def clean_matricula(self):
        matricula = (self.cleaned_data.get('matricula') or '').strip()
        if not matricula:
            raise forms.ValidationError(_('A matrícula é obrigatória.'))
        validar_matricula(matricula)
        if (
            PerfilUsuario.objects.filter(matricula__iexact=matricula)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise forms.ValidationError(_('Já existe um usuário cadastrado com esta matrícula.'))
        return matricula

    def clean(self):
        cleaned_data = super().clean()
        nova_senha = cleaned_data.get('nova_senha') or ''
        if nova_senha:
            usuario_ref = self.instance.user or User(
                username=cleaned_data.get('email') or 'usuario',
                email=cleaned_data.get('email') or '',
            )
            try:
                validate_password(nova_senha, user=usuario_ref)
            except DjangoValidationError as exc:
                self.add_error('nova_senha', list(exc.messages))
        return cleaned_data


@admin.register(PerfilUsuario)
class PerfilUsuarioAdmin(admin.ModelAdmin):
    list_display = (
        'nome',
        'matricula',
        'email',
        'tipo',
        'turma',
        'conta_vinculada',
        'ativo',
        'precisa_trocar_senha',
    )
    list_filter = ('tipo', 'ativo', 'precisa_trocar_senha', 'turma')
    search_fields = ('nome', 'matricula', 'email', 'telefone')
    ordering = ('nome',)
    autocomplete_fields = ['turma']
    readonly_fields = ('id', 'user', 'criado_em', 'atualizado_em')
    actions = ('ativar_usuarios_selecionados', 'desativar_usuarios_selecionados')

    @admin.display(description='Conta Auth', boolean=True)
    def conta_vinculada(self, obj):
        return bool(obj.user_id)

    def get_form(self, request, obj=None, **kwargs):
        defaults = {}
        if obj is None:
            defaults['form'] = PerfilUsuarioCreationForm
        else:
            defaults['form'] = PerfilUsuarioChangeForm
        defaults.update(kwargs)
        return super().get_form(request, obj, **defaults)

    def get_fieldsets(self, request, obj=None):
        if obj is None:
            return (
                (
                    'Provisionamento de Acesso',
                    {
                        'fields': ('tipo', 'nome', 'email', 'matricula', 'telefone'),
                        'description': (
                            'Fluxo oficial do Superusuário para cadastrar Professores/Bibliotecários '
                            'em um único passo (cria o acesso e envia e-mail de boas-vindas).'
                        ),
                    },
                ),
                (
                    'Credenciais e Vínculo Escolar',
                    {
                        'fields': ('senha_inicial', 'precisa_trocar_senha', 'turma', 'ativo'),
                    },
                ),
            )

        return (
            (
                'Dados do Usuário',
                {
                    'fields': ('tipo', 'nome', 'email', 'matricula', 'telefone', 'turma'),
                },
            ),
            (
                'Status e Segurança',
                {
                    'fields': ('ativo', 'precisa_trocar_senha', 'nova_senha', 'user'),
                },
            ),
            (
                'Auditoria',
                {
                    'classes': ('collapse',),
                    'fields': ('id', 'criado_em', 'atualizado_em'),
                },
            ),
        )

    def save_model(self, request, obj, form, change):
        if not change:
            perfil, senha_temporaria = criar_usuario(
                nome=form.cleaned_data['nome'],
                email=form.cleaned_data['email'],
                matricula=form.cleaned_data['matricula'],
                tipo=form.cleaned_data['tipo'],
                turma=form.cleaned_data.get('turma'),
                telefone=form.cleaned_data.get('telefone'),
                ativo=form.cleaned_data.get('ativo', True),
                senha=form.cleaned_data.get('senha_inicial') or None,
                precisa_trocar_senha=form.cleaned_data.get('precisa_trocar_senha', True),
            )
            obj.pk = perfil.pk
            obj.id = perfil.id
            obj.user = perfil.user
            obj.user_id = perfil.user_id
            obj.turma = perfil.turma
            obj.precisa_trocar_senha = perfil.precisa_trocar_senha
            obj.criado_em = perfil.criado_em
            obj.atualizado_em = perfil.atualizado_em

            if senha_temporaria:
                self.message_user(
                    request,
                    f'Usuário "{perfil.nome}" ({perfil.get_tipo_display()}) criado com sucesso! '
                    f'Senha temporária (exibida uma única vez): {senha_temporaria}',
                    level=messages.SUCCESS,
                )
            else:
                self.message_user(
                    request,
                    f'Usuário "{perfil.nome}" ({perfil.get_tipo_display()}) criado e e-mail de '
                    f'boas-vindas agendado.',
                    level=messages.SUCCESS,
                )
            return

        dados = {
            'nome': form.cleaned_data['nome'],
            'email': form.cleaned_data['email'],
            'matricula': form.cleaned_data['matricula'],
            'turma': form.cleaned_data.get('turma'),
            'telefone': form.cleaned_data.get('telefone'),
            'ativo': form.cleaned_data.get('ativo', True),
            'precisa_trocar_senha': form.cleaned_data.get('precisa_trocar_senha', False),
        }
        nova_senha = form.cleaned_data.get('nova_senha')
        if nova_senha:
            dados['senha'] = nova_senha

        try:
            perfil_atualizado = atualizar_usuario(obj, ator_user=request.user, **dados)
        except DjangoValidationError as exc:
            erro_msg = '; '.join(
                msg for msgs in exc.message_dict.values() for msg in msgs
            ) if hasattr(exc, 'message_dict') else '; '.join(exc.messages)
            self.message_user(request, erro_msg, level=messages.ERROR)
            return

        novo_tipo = form.cleaned_data.get('tipo')
        if novo_tipo and perfil_atualizado.tipo != novo_tipo:
            perfil_atualizado.tipo = novo_tipo
            if novo_tipo == PerfilUsuario.TIPO_BIBLIOTECARIO:
                perfil_atualizado.turma = None
                perfil_atualizado.save(update_fields=['tipo', 'turma', 'atualizado_em'])
            else:
                perfil_atualizado.save(update_fields=['tipo', 'atualizado_em'])

        obj.nome = perfil_atualizado.nome
        obj.email = perfil_atualizado.email
        obj.matricula = perfil_atualizado.matricula
        obj.tipo = perfil_atualizado.tipo
        obj.turma = perfil_atualizado.turma
        obj.ativo = perfil_atualizado.ativo
        obj.precisa_trocar_senha = perfil_atualizado.precisa_trocar_senha

        if nova_senha:
            self.message_user(
                request,
                f'Senha de "{perfil_atualizado.nome}" redefinida com sucesso.',
                level=messages.SUCCESS,
            )

    @admin.action(description='Ativar usuários selecionados (sincroniza Auth)')
    def ativar_usuarios_selecionados(self, request, queryset):
        ativados = 0
        for perfil in queryset.select_related('user'):
            if not perfil.ativo or (perfil.user_id and not perfil.user.is_active):
                atualizar_usuario(perfil, ativo=True)
                ativados += 1
        self.message_user(
            request,
            f'{ativados} usuário(s) ativado(s) com sincronização de conta de acesso.',
            level=messages.SUCCESS,
        )

    @admin.action(description='Desativar usuários selecionados (bloqueia login)')
    def desativar_usuarios_selecionados(self, request, queryset):
        desativados = 0
        pulou_proprio = False

        for perfil in queryset.select_related('user'):
            try:
                if perfil.ativo or (perfil.user_id and perfil.user.is_active):
                    atualizar_usuario(perfil, ator_user=request.user, ativo=False)
                    desativados += 1
            except DjangoValidationError:
                pulou_proprio = True

        if pulou_proprio:
            self.message_user(
                request,
                'Sua própria conta foi preservada ativa (não é permitido desativar a si mesmo).',
                level=messages.WARNING,
            )

        if desativados > 0:
            self.message_user(
                request,
                f'{desativados} usuário(s) desativado(s) com bloqueio imediato de login.',
                level=messages.SUCCESS,
            )
        elif not pulou_proprio:
            self.message_user(
                request,
                'Os usuários selecionados já estavam desativados.',
                level=messages.INFO,
            )
