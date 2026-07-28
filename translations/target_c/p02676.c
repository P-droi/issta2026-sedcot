int main() {

    int a, i;
    char s[101];

    scanf("%d", &a);
    scanf("%s", s);

    for (i = 1; s[i] != '\0'; ++i);

    if (a >= i) {
        printf("%s", s);

    }
    else {
        printf("%.*s", a, s);
        printf("...");
    }
    return 0;
}