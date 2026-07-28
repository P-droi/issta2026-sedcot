#include <stdio.h>

int main(void)
{
    int a, b, c, i;
    scanf("%d%d%d", &a, &b, &c);

    printf("%d\n", b / a > c ? c : b / a);

    return 0;
}