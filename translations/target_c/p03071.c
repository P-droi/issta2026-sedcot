#include <stdio.h>

int main(void)
{
    int a, b;
    scanf("%d %d", &a, &b);

    printf("%d\n", a == b ? a + b : a > b ? a * 2 - 1 : b * 2 - 1);
    return 0;
}