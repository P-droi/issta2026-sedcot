#include <stdio.h>

int main()
{
    int a;
    char S[16];
    scanf("%d\n%s", &a, S);
    printf("%s\n", a >= 3200 ? S : "red");
    return 0;
}
