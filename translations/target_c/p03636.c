#include<stdio.h>
#include<stdlib.h>
#include<string.h>

int main(void){
    char s[101];
    scanf("%s", s);
    printf("%c%d%c\n", s[0],(int)strlen(s)-2, s[(int)strlen(s)-1]);
    return 0;
}
