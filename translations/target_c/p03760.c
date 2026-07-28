#include <stdio.h>

char  O[60], E[60];

int main(void)
{
    int i;
    scanf("%s\n%s", O, E);
    for(i = 0; E[i]!='\0'; i++) {
        printf("%c%c",O[i], E[i]);
    }
    printf("%s\n", O+i);
    return 0;
}
